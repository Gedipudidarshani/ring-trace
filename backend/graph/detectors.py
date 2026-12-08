"""
RingTrace: Graph Pattern and Typology Detectors
Extracts deterministic candidate financial crime patterns from the temporal transaction graph.
Note: Detected patterns are treated as INDICATORS/HYPOTHESES, not evidence of criminal guilt.
"""

from typing import List, Dict, Any
from datetime import datetime
from backend.models.schemas import Transaction, DetectedPattern
from backend.graph.temporal_graph import TemporalTransactionGraph, parse_iso


class CandidatePatternDetector:
    """
    Executes algorithmic candidate detection over the temporal graph.
    Computes rigorous graph and velocity metrics without any generative hallucination.
    """

    def __init__(self, graph: TemporalTransactionGraph):
        self.graph = graph
        self.transactions = graph.raw_transactions

    def detect_all_patterns(self) -> List[DetectedPattern]:
        """Runs the complete suite of pattern extractors."""
        patterns: List[DetectedPattern] = []
        patterns.extend(self.detect_cycles())
        patterns.extend(self.detect_layering_chains())
        patterns.extend(self.detect_rapid_pass_through())
        patterns.extend(self.detect_fan_in())
        patterns.extend(self.detect_fan_out())
        patterns.extend(self.detect_aggregate_pass_through())
        patterns.extend(self.detect_structuring())
        return patterns

    # Reporting-threshold ladder (INR) used by the structuring detector.
    STRUCTURING_THRESHOLDS = (50_000.0, 100_000.0, 200_000.0, 1_000_000.0)

    def detect_aggregate_pass_through(self, window_hours: float = 24.0) -> List[DetectedPattern]:
        """
        Many-to-one-then-out: an account collects from >= 2 distinct sources and, within
        `window_hours` of the last collected inflow, forwards ~the aggregate onward.
        The 1:1 pass-through detector cannot see this (4 x ~96k in, 1 x 380k out has ratio 3.9
        against any single inflow), which is exactly the classic smurfing exit.
        """
        patterns, n = [], 0
        for acc_id, node in self.graph.nodes.items():
            ins = sorted((self.graph.tx_by_id[t] for t in node["transactions_in"]),
                         key=lambda t: parse_iso(t.timestamp))
            outs = [self.graph.tx_by_id[t] for t in node["transactions_out"]]
            if len(ins) < 2 or not outs:
                continue
            for tout in outs:
                t_out = parse_iso(tout.timestamp)
                prior = [t for t in ins
                         if 0 <= (t_out - parse_iso(t.timestamp)).total_seconds() / 3600.0 <= window_hours]
                if len({t.source_account for t in prior}) < 2:
                    continue
                agg = sum(t.amount for t in prior)
                if agg <= 0 or not (0.8 <= tout.amount / agg <= 1.1):
                    continue
                delay = (t_out - parse_iso(prior[-1].timestamp)).total_seconds() / 3600.0
                n += 1
                patterns.append(DetectedPattern(
                    pattern_id=f"PAT-AGG-{n:03d}",
                    pattern_type="aggregate_pass_through",
                    severity="high" if delay <= 6.0 else "medium",
                    title=f"Aggregate Pass-Through at '{acc_id}'",
                    description=(f"'{acc_id}' collected {agg:,.0f} from {len({t.source_account for t in prior})} "
                                 f"sources and forwarded {tout.amount:,.0f} ({tout.amount / agg:.0%}) "
                                 f"{delay:.2f}h after the last inflow."),
                    involved_accounts=sorted({t.source_account for t in prior} | {acc_id, tout.destination_account}),
                    involved_transactions=[t.transaction_id for t in prior] + [tout.transaction_id],
                    metrics={
                        "intermediary_account": acc_id,
                        "aggregate_inflow": round(agg, 2),
                        "outflow_amount": tout.amount,
                        "distinct_sources": len({t.source_account for t in prior}),
                        "transit_delay_hours": round(delay, 2),
                        "flow_retention_ratio": round(tout.amount / agg, 2),
                    }
                ))
        return patterns

    def detect_structuring(self, window_hours: float = 48.0) -> List[DetectedPattern]:
        """
        Structuring: >= 3 deposits to the same payee within `window_hours`, each 90-100% of a
        reporting threshold, with NON-identical amounts. Identical amounts are excluded on
        purpose: a fixed repeated value is the signature of payroll/EMI, not of evasion.
        """
        patterns, n = [], 0
        by_dst = {}
        for tx in self.transactions:
            by_dst.setdefault(tx.destination_account, []).append(tx)
        for dst, txs in by_dst.items():
            for thr in self.STRUCTURING_THRESHOLDS:
                near = sorted((t for t in txs if 0.90 * thr <= t.amount < thr),
                              key=lambda t: parse_iso(t.timestamp))
                if len(near) < 3 or len({t.amount for t in near}) < 2:
                    continue
                span = (parse_iso(near[-1].timestamp) - parse_iso(near[0].timestamp)).total_seconds() / 3600.0
                if span > window_hours:
                    continue
                n += 1
                patterns.append(DetectedPattern(
                    pattern_id=f"PAT-STRUCT-{n:03d}",
                    pattern_type="structuring",
                    severity="high",
                    title=f"Sub-Threshold Structuring into '{dst}'",
                    description=(f"{len(near)} transfers of {min(t.amount for t in near):,.0f}-"
                                 f"{max(t.amount for t in near):,.0f} (each just under {thr:,.0f}) "
                                 f"reached '{dst}' within {span:.1f}h."),
                    involved_accounts=sorted({t.source_account for t in near} | {dst}),
                    involved_transactions=[t.transaction_id for t in near],
                    metrics={"threshold": thr, "transfer_count": len(near),
                             "span_hours": round(span, 2), "total_amount": round(sum(t.amount for t in near), 2)}
                ))
        return patterns

    def detect_cycles(self) -> List[DetectedPattern]:
        """Detect circular flows / transaction rings (A -> B -> C -> A)."""
        cycles = self.graph.find_temporal_cycles(max_hops=6)
        patterns = []
        for i, cyc in enumerate(cycles, 1):
            patterns.append(DetectedPattern(
                pattern_id=f"PAT-CYC-{i:03d}",
                pattern_type="cycle_ring",
                severity="high",
                title=f"Circular Transaction Flow ({cyc['hop_count']} hops)",
                description=(
                    f"Funds circulate through {len(cyc['accounts'])-1} distinct accounts "
                    f"and return to origin '{cyc['accounts'][0]}' within {cyc['duration_hours']} hours."
                ),
                involved_accounts=cyc["accounts"][:-1],
                involved_transactions=cyc["transaction_ids"],
                metrics={
                    "hop_count": cyc["hop_count"],
                    "duration_hours": cyc["duration_hours"],
                    "start_time": cyc["start_time"],
                    "end_time": cyc["end_time"],
                    "total_flow_amount": sum(cyc["amounts"])
                }
            ))
        return patterns

    @staticmethod
    def _value_conserved(path_txs) -> bool:
        """Each hop forwards 70-130% of the previous hop: money, not unrelated transfers, is being chained."""
        return all(0.7 <= b.amount / a.amount <= 1.3 for a, b in zip(path_txs, path_txs[1:]) if a.amount > 0)

    def detect_layering_chains(self) -> List[DetectedPattern]:
        """
        Multi-hop layering with value conservation, at two time scales:
          fast : >= 3 hops within 48h
          slow : >= 4 hops within 14 days (catches deliberately slowed chains that evade the fast window)
        Without the conservation test, any three unrelated sequential transfers formed a "chain".
        """
        candidates = []
        for window, min_hops, scale in ((48.0, 3, "fast"), (336.0, 4, "slow")):
            for p in self.graph.find_time_respecting_paths(max_hops=8, max_window_hours=window):
                if p.hop_count >= min_hops and self._value_conserved([self.graph.tx_by_id[t] for t in p.transaction_ids]):
                    candidates.append((p, scale))
        candidates.sort(key=lambda x: (x[0].hop_count, -x[0].total_duration_hours), reverse=True)

        patterns, seen = [], set()
        for p, scale in candidates:
            sig = tuple(sorted(p.transaction_ids))
            if sig in seen:
                continue
            seen.add(sig)
            if len(patterns) >= 5:
                break
            patterns.append(DetectedPattern(
                pattern_id=f"PAT-LAY-{len(patterns) + 1:03d}",
                pattern_type="multi_hop_layering",
                severity="high" if p.hop_count >= 4 else "medium",
                title=f"{'Slow ' if scale == 'slow' else ''}Multi-Hop Layering Chain ({p.hop_count} hops)",
                description=(
                    f"Value-conserving fund movement across {len(p.accounts)} accounts "
                    f"completed in {p.total_duration_hours} hours with velocity {p.velocity_rate} / hr."
                ),
                involved_accounts=p.accounts,
                involved_transactions=p.transaction_ids,
                metrics={
                    "hop_count": p.hop_count,
                    "total_duration_hours": p.total_duration_hours,
                    "velocity_rate": p.velocity_rate,
                    "total_amount": p.total_amount,
                    "time_scale": scale,
                }
            ))
        return patterns

    def detect_rapid_pass_through(self) -> List[DetectedPattern]:
        """
        Detect intermediary accounts that receive funds and forward > 80% 
        of the amount within a short time threshold (<= 6 hours).
        """
        patterns = []
        pat_counter = 0

        for acc_id, node in self.graph.nodes.items():
            txs_in = [self.graph.tx_by_id[tid] for tid in node["transactions_in"]]
            txs_out = [self.graph.tx_by_id[tid] for tid in node["transactions_out"]]

            if not txs_in or not txs_out:
                continue

            for tin in txs_in:
                t_in_time = parse_iso(tin.timestamp)
                for tout in txs_out:
                    t_out_time = parse_iso(tout.timestamp)
                    if t_out_time < t_in_time:
                        continue  # Inflow must precede outflow

                    delta_hrs = (t_out_time - t_in_time).total_seconds() / 3600.0
                    if 0.0 <= delta_hrs <= 6.0:
                        # Check amount ratio
                        pass_through_ratio = tout.amount / max(tin.amount, 0.01)
                        if 0.70 <= pass_through_ratio <= 1.30:  # Passed through roughly equivalent sum
                            pat_counter += 1
                            patterns.append(DetectedPattern(
                                pattern_id=f"PAT-RPT-{pat_counter:03d}",
                                pattern_type="rapid_pass_through",
                                severity="high" if delta_hrs <= 2.0 else "medium",
                                title=f"Rapid Pass-Through at Intermediary '{acc_id}'",
                                description=(
                                    f"Account '{acc_id}' received {tin.amount} {tin.currency} and forwarded "
                                    f"{tout.amount} {tout.currency} within {delta_hrs:.2f} hours (ratio: {pass_through_ratio:.2f})."
                                ),
                                involved_accounts=[tin.source_account, acc_id, tout.destination_account],
                                involved_transactions=[tin.transaction_id, tout.transaction_id],
                                metrics={
                                    "intermediary_account": acc_id,
                                    "inflow_amount": tin.amount,
                                    "outflow_amount": tout.amount,
                                    "transit_delay_hours": round(delta_hrs, 2),
                                    "flow_retention_ratio": round(pass_through_ratio, 2)
                                }
                            ))
                            if pat_counter >= 5:
                                return patterns
        return patterns

    FAN_WINDOW_HOURS = 48.0

    def _densest_window(self, tx_ids: List[str], counterpart, window_hours: float):
        """Largest set of transactions inside one sliding window that has the most distinct counterparties."""
        txs = sorted((self.graph.tx_by_id[t] for t in tx_ids), key=lambda t: parse_iso(t.timestamp))
        best = []
        lo = 0
        for hi in range(len(txs)):
            while (parse_iso(txs[hi].timestamp) - parse_iso(txs[lo].timestamp)).total_seconds() / 3600.0 > window_hours:
                lo += 1
            window = txs[lo:hi + 1]
            if len({counterpart(t) for t in window}) > len({counterpart(t) for t in best}):
                best = list(window)
        return best

    def detect_fan_in(self) -> List[DetectedPattern]:
        """Aggregation: >= 3 distinct sources paying one account WITHIN 48h (the window is enforced)."""
        patterns = []
        for acc_id, node in self.graph.nodes.items():
            window = self._densest_window(node["transactions_in"], lambda t: t.source_account, self.FAN_WINDOW_HOURS)
            src_accs = sorted({t.source_account for t in window})
            if len(src_accs) >= 3:
                total = sum(t.amount for t in window)
                patterns.append(DetectedPattern(
                    pattern_id=f"PAT-FANIN-{len(patterns) + 1:03d}",
                    pattern_type="fan_in_aggregation",
                    severity="medium",
                    title=f"Fan-In Aggregation into '{acc_id}'",
                    description=(f"Account '{acc_id}' aggregated funds from {len(src_accs)} distinct sources "
                                 f"totaling {total:,.2f} across {len(window)} transactions within {self.FAN_WINDOW_HOURS:.0f}h."),
                    involved_accounts=src_accs + [acc_id],
                    involved_transactions=[t.transaction_id for t in window],
                    metrics={"collector_account": acc_id, "distinct_sources": len(src_accs),
                             "total_aggregated_amount": round(total, 2)}
                ))
        return patterns

    def detect_fan_out(self) -> List[DetectedPattern]:
        """Disbursement: one account paying >= 3 distinct destinations WITHIN 48h."""
        patterns = []
        for acc_id, node in self.graph.nodes.items():
            window = self._densest_window(node["transactions_out"], lambda t: t.destination_account, self.FAN_WINDOW_HOURS)
            dst_accs = sorted({t.destination_account for t in window})
            if len(dst_accs) >= 3:
                total = sum(t.amount for t in window)
                patterns.append(DetectedPattern(
                    pattern_id=f"PAT-FANOUT-{len(patterns) + 1:03d}",
                    pattern_type="fan_out_distribution",
                    severity="medium",
                    title=f"Fan-Out Distribution from '{acc_id}'",
                    description=(f"Account '{acc_id}' distributed funds to {len(dst_accs)} distinct destinations "
                                 f"totaling {total:,.2f} across {len(window)} transactions within {self.FAN_WINDOW_HOURS:.0f}h."),
                    involved_accounts=[acc_id] + dst_accs,
                    involved_transactions=[t.transaction_id for t in window],
                    metrics={"distributor_account": acc_id, "distinct_destinations": len(dst_accs),
                             "total_distributed_amount": round(total, 2)}
                ))
        return patterns
