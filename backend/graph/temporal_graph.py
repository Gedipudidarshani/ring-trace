"""
RingTrace: Temporal Transaction Graph Engine
Pure Python implementation of a time-respecting directed financial transaction graph.
Preserves strict chronological ordering, edge attributes, and path constraints.
"""

from typing import List, Dict, Any, Tuple, Optional, Set
from datetime import datetime, timezone
from collections import defaultdict
from functools import lru_cache
from backend.models.schemas import Transaction, AccountNode, GraphPath


@lru_cache(maxsize=65536)
def parse_iso(ts_str: str) -> datetime:
    """Safely parse ISO timestamp string into a timezone-aware UTC datetime."""
    clean_str = ts_str.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(clean_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception as e:
        raise ValueError(f"Invalid timestamp format '{ts_str}': {e}")


class TemporalTransactionGraph:
    """
    Time-aware directed graph representing accounts (nodes) and transactions (edges).
    Enforces that valid flows must respect causal time order (t_i <= t_{i+1}).
    """

    # Hard ceilings so enumeration cannot blow up on dense graphs (DFS is exponential).
    MAX_PATHS = 5000
    MAX_CYCLES = 500

    def __init__(self, transactions: List[Transaction]):
        self.raw_transactions = transactions
        self.nodes: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
            "in_degree": 0,
            "out_degree": 0,
            "total_in": 0.0,
            "total_out": 0.0,
            "transactions_in": [],
            "transactions_out": [],
            "first_seen": None,
            "last_seen": None
        })
        self.adjacency: Dict[str, List[Transaction]] = defaultdict(list)
        self.reverse_adjacency: Dict[str, List[Transaction]] = defaultdict(list)
        self.tx_by_id: Dict[str, Transaction] = {}
        
        self._build_graph()

    def _build_graph(self):
        """Construct the adjacency lists and compute account-level properties."""
        for tx in self.raw_transactions:
            self.tx_by_id[tx.transaction_id] = tx
            src = tx.source_account
            dst = tx.destination_account
            tx_time = parse_iso(tx.timestamp)
            
            # Record edges
            self.adjacency[src].append(tx)
            self.reverse_adjacency[dst].append(tx)
            
            # Update source stats
            src_node = self.nodes[src]
            src_node["out_degree"] += 1
            src_node["total_out"] += tx.amount
            src_node["transactions_out"].append(tx.transaction_id)
            if src_node["first_seen"] is None or tx_time < src_node["first_seen"]:
                src_node["first_seen"] = tx_time
            if src_node["last_seen"] is None or tx_time > src_node["last_seen"]:
                src_node["last_seen"] = tx_time
                
            # Update dest stats
            dst_node = self.nodes[dst]
            dst_node["in_degree"] += 1
            dst_node["total_in"] += tx.amount
            dst_node["transactions_in"].append(tx.transaction_id)
            if dst_node["first_seen"] is None or tx_time < dst_node["first_seen"]:
                dst_node["first_seen"] = tx_time
            if dst_node["last_seen"] is None or tx_time > dst_node["last_seen"]:
                dst_node["last_seen"] = tx_time

        # Sort outgoing edges by timestamp for time-respecting searches
        for src in self.adjacency:
            self.adjacency[src].sort(key=lambda x: parse_iso(x.timestamp))

    def get_account_nodes(self) -> List[AccountNode]:
        """Convert internal node stats to validated AccountNode schemas."""
        account_nodes = []
        for acc_id, stats in self.nodes.items():
            first_s = stats["first_seen"].isoformat() if stats["first_seen"] else None
            last_s = stats["last_seen"].isoformat() if stats["last_seen"] else None
            
            # Simple heuristic classification of account type for evidence pack
            in_deg = stats["in_degree"]
            out_deg = stats["out_degree"]
            if in_deg >= 4 and out_deg <= 1:
                acc_type = "aggregator_sink"
            elif out_deg >= 4 and in_deg <= 1:
                acc_type = "disbursement_source"
            elif in_deg >= 1 and out_deg >= 1:
                acc_type = "intermediary"
            else:
                acc_type = "individual"

            account_nodes.append(AccountNode(
                account_id=acc_id,
                account_type=acc_type,
                declared_purpose=None,  # Not present in synthetic transactions (flagged as unknown)
                risk_tier="elevated" if (in_deg + out_deg > 5) else "standard",
                first_seen=first_s,
                last_seen=last_s
            ))
        return account_nodes

    def find_time_respecting_paths(
        self, 
        max_hops: int = 6, 
        max_window_hours: float = 72.0
    ) -> List[GraphPath]:
        """
        DFS to discover all valid directed paths where transactions occur in chronological order:
        t(tx_0) <= t(tx_1) <= ... <= t(tx_k) within max_window_hours.
        """
        discovered_paths: List[GraphPath] = []
        path_counter = 0

        def dfs(
            current_acc: str, 
            visited_accs: List[str], 
            visited_txs: List[Transaction]
        ):
            nonlocal path_counter
            if path_counter >= self.MAX_PATHS:
                return
            if len(visited_txs) >= 2:
                # Valid multi-hop path candidate
                t_start = parse_iso(visited_txs[0].timestamp)
                t_end = parse_iso(visited_txs[-1].timestamp)
                duration_hrs = max(0.01, (t_end - t_start).total_seconds() / 3600.0)
                tot_amt = sum(tx.amount for tx in visited_txs)
                
                path_counter += 1
                discovered_paths.append(GraphPath(
                    path_id=f"PATH-{path_counter:03d}",
                    accounts=list(visited_accs),
                    transaction_ids=[t.transaction_id for t in visited_txs],
                    start_time=visited_txs[0].timestamp,
                    end_time=visited_txs[-1].timestamp,
                    total_duration_hours=round(duration_hrs, 2),
                    total_amount=round(tot_amt, 2),
                    is_chronological=True,
                    hop_count=len(visited_txs),
                    velocity_rate=round(tot_amt / duration_hrs, 2)
                ))

            if len(visited_txs) >= max_hops:
                return

            last_time = parse_iso(visited_txs[-1].timestamp) if visited_txs else None
            start_time = parse_iso(visited_txs[0].timestamp) if visited_txs else None

            for next_tx in self.adjacency[current_acc]:
                next_time = parse_iso(next_tx.timestamp)
                
                # Check chronological constraint
                if last_time and next_time < last_time:
                    continue  # Violates causal time ordering
                
                # Check max time window from origin
                if start_time and (next_time - start_time).total_seconds() / 3600.0 > max_window_hours:
                    continue
                
                next_acc = next_tx.destination_account
                # Avoid simple loops in basic paths (cycles are handled separately)
                if next_acc in visited_accs:
                    continue

                visited_accs.append(next_acc)
                visited_txs.append(next_tx)
                dfs(next_acc, visited_accs, visited_txs)
                visited_txs.pop()
                visited_accs.pop()

        # Run DFS from accounts that have outgoing transactions
        for start_acc in list(self.adjacency.keys()):
            for first_tx in self.adjacency[start_acc]:
                dfs(
                    first_tx.destination_account, 
                    [start_acc, first_tx.destination_account], 
                    [first_tx]
                )

        return discovered_paths

    def find_temporal_cycles(self, max_hops: int = 6) -> List[Dict[str, Any]]:
        """
        Find circular flows where funds return to an earlier account in the chain
        in strict chronological sequence: A -> B -> ... -> A.
        """
        cycles = []
        cycle_idx = 0

        def cycle_dfs(
            start_acc: str, 
            curr_acc: str, 
            visited_accs: List[str], 
            visited_txs: List[Transaction]
        ):
            nonlocal cycle_idx
            if len(visited_txs) > max_hops or cycle_idx >= self.MAX_CYCLES:
                return

            last_time = parse_iso(visited_txs[-1].timestamp) if visited_txs else None

            for next_tx in self.adjacency[curr_acc]:
                next_time = parse_iso(next_tx.timestamp)
                if last_time and next_time < last_time:
                    continue  # Time constraint violated

                next_acc = next_tx.destination_account

                if next_acc == start_acc and len(visited_txs) >= 2:
                    # Completed cycle
                    all_txs = visited_txs + [next_tx]
                    t_start = parse_iso(all_txs[0].timestamp)
                    t_end = parse_iso(all_txs[-1].timestamp)
                    duration_hrs = max(0.01, (t_end - t_start).total_seconds() / 3600.0)
                    cycle_idx += 1
                    cycles.append({
                        "cycle_id": f"CYC-{cycle_idx:03d}",
                        "accounts": visited_accs + [start_acc],
                        "transaction_ids": [t.transaction_id for t in all_txs],
                        "amounts": [t.amount for t in all_txs],
                        "duration_hours": round(duration_hrs, 2),
                        "start_time": all_txs[0].timestamp,
                        "end_time": all_txs[-1].timestamp,
                        "hop_count": len(all_txs)
                    })
                    continue

                if next_acc not in visited_accs:
                    visited_accs.append(next_acc)
                    visited_txs.append(next_tx)
                    cycle_dfs(start_acc, next_acc, visited_accs, visited_txs)
                    visited_txs.pop()
                    visited_accs.pop()

        for origin_acc in list(self.adjacency.keys()):
            for first_tx in self.adjacency[origin_acc]:
                cycle_dfs(
                    origin_acc, 
                    first_tx.destination_account, 
                    [origin_acc, first_tx.destination_account], 
                    [first_tx]
                )

        # De-duplicate cycles that share the exact set of transactions
        unique_cycles = []
        seen_tx_sets = set()
        for c in cycles:
            tx_key = tuple(sorted(c["transaction_ids"]))
            if tx_key not in seen_tx_sets:
                seen_tx_sets.add(tx_key)
                unique_cycles.append(c)

        return unique_cycles

    def compute_account_retention(self, account_id: str) -> Dict[str, Any]:
        """
        Intrinsic Graph Algorithm: Balance & Capital Retention Dynamics.

        Only accounts that BOTH receive and send carry a retention signal. Pure sources
        (no inflow) and pure sinks (no outflow) say nothing about working capital, so they are
        classified "endpoint" -- the old code mislabelled every sender-only account as an
        "operating capital" account (|in-out|/max == 1.0), manufacturing counter-evidence.

        retention = (in - out) / in : the share of received funds that stayed in the account.
        Outflow exceeding inflow means the account drew on pre-existing balance, not retention.
        """
        node = self.nodes.get(account_id)
        if not node:
            return {"account_id": account_id, "retention_ratio": 0.0, "classification": "unknown"}

        # Only valid (positive) amounts carry balance information; a corrupted negative record
        # must not masquerade as retained capital. Data defects are the Provenance test's job.
        tin = sum(max(self.tx_by_id[t].amount, 0.0) for t in node["transactions_in"])
        tout = sum(max(self.tx_by_id[t].amount, 0.0) for t in node["transactions_out"])
        if tin <= 0 or tout <= 0:
            return {"account_id": account_id, "total_in": tin, "total_out": tout,
                    "retention_ratio": 0.0, "classification": "endpoint"}

        retention = (tin - tout) / tin
        if retention > 0.25:
            classification = "operating_capital_retention"
        elif abs(retention) <= 0.15:
            classification = "conduit_pass_through"
        elif retention < 0:
            classification = "net_outflow_from_prior_balance"
        else:
            classification = "mixed_intermediary"

        return {
            "account_id": account_id,
            "total_in": tin,
            "total_out": tout,
            "retention_ratio": round(retention, 2),
            "classification": classification
        }

    def compute_flow_reciprocity(self, account_a: str, account_b: str) -> Dict[str, Any]:
        """
        Intrinsic Graph Algorithm: Flow Reciprocity & Two-Way Commerce.
        Mule networks are strictly unidirectional (A -> B).
        Legitimate commercial counterparties often exhibit bidirectional flows (refunds, rebates, trade).
        """
        txs_forward = [t for t in self.adjacency[account_a] if t.destination_account == account_b]
        txs_reverse = [t for t in self.adjacency[account_b] if t.destination_account == account_a]

        vol_forward = sum(t.amount for t in txs_forward)
        vol_reverse = sum(t.amount for t in txs_reverse)
        tot_vol = vol_forward + vol_reverse

        reciprocity = (2.0 * min(vol_forward, vol_reverse) / tot_vol) if tot_vol > 0 else 0.0

        return {
            "account_pair": [account_a, account_b],
            "forward_volume": vol_forward,
            "reverse_volume": vol_reverse,
            "reciprocity_score": round(reciprocity, 2),
            "is_bidirectional": reciprocity > 0.10
        }

    def detect_amount_clustering(self, min_count: int = 2) -> List[Dict[str, Any]]:
        """
        Intrinsic Graph Algorithm: Exact-Amount Recurrence & Cadence.

        A recurrence only counts when the SAME account is the common counterparty
        (same payer sending one amount repeatedly = payroll/retainer/EMI, or same payee
        receiving it). The old code grouped by amount alone, so two unrelated transfers that
        happened to share a value were reported as "recurring payroll".
        """
        groups: Dict[Tuple[str, str, float], List[Transaction]] = defaultdict(list)
        for tx in self.raw_transactions:
            groups[("src", tx.source_account, tx.amount)].append(tx)
            groups[("dst", tx.destination_account, tx.amount)].append(tx)

        results, seen = [], set()
        for (role, anchor, amt), tx_list in groups.items():
            if len(tx_list) < min_count:
                continue
            key = tuple(sorted(t.transaction_id for t in tx_list))
            if key in seen:
                continue
            seen.add(key)
            counterparts = {t.destination_account if role == "src" else t.source_account for t in tx_list}
            times = sorted(parse_iso(t.timestamp) for t in tx_list)
            span_h = (times[-1] - times[0]).total_seconds() / 3600.0
            results.append({
                "amount": amt,
                "frequency": len(tx_list),
                "anchor_account": anchor,
                "anchor_role": "payer" if role == "src" else "payee",
                "distinct_counterparties": len(counterparts),
                "span_hours": round(span_h, 2),
                "transaction_ids": [t.transaction_id for t in tx_list],
                "involved_accounts": sorted({t.source_account for t in tx_list} | {t.destination_account for t in tx_list}),
                "earliest_timestamp": min(t.timestamp for t in tx_list),
                "latest_timestamp": max(t.timestamp for t in tx_list)
            })
        return sorted(results, key=lambda x: x["frequency"], reverse=True)

    def find_ordering_anomalies(self, max_gap_hours: float = 72.0) -> List[Dict[str, Any]]:
        """
        Flow-of-funds causality check on the RAW data (not on graph-built paths).

        Flags an account that forwards an amount-compatible sum BEFORE the matching inflow
        arrives, when that inflow is not simply the closing leg of a cycle that started at
        the outflow. This catches retrocausal timestamps; path-level checks cannot, because
        paths are constructed in time order and so are chronological by definition.
        A pre-existing balance is a possible innocent explanation, so findings are reported
        as anomalies for the analyst, not as proof of corruption.
        """
        anomalies = []
        for acc, node in self.nodes.items():
            ins = [self.tx_by_id[t] for t in node["transactions_in"]]
            outs = [self.tx_by_id[t] for t in node["transactions_out"]]
            for tin in ins:
                t_in = parse_iso(tin.timestamp)
                for tout in outs:
                    t_out = parse_iso(tout.timestamp)
                    gap_h = (t_in - t_out).total_seconds() / 3600.0
                    if not (0 < gap_h <= max_gap_hours):
                        continue
                    if tin.amount <= 0 or not (0.7 <= tout.amount / tin.amount <= 1.3):
                        continue
                    if self._reaches(tout, tin):
                        continue  # cycle closure: the inflow is downstream of that outflow
                    anomalies.append({
                        "account": acc,
                        "outflow_tx": tout.transaction_id,
                        "inflow_tx": tin.transaction_id,
                        "outflow_time": tout.timestamp,
                        "inflow_time": tin.timestamp,
                        "gap_hours": round(gap_h, 2),
                        "detail": (f"'{acc}' forwarded {tout.amount:,.0f} at {tout.timestamp} but the "
                                   f"matching inflow {tin.transaction_id} is dated {gap_h:.1f}h later.")
                    })
        return anomalies

    def _reaches(self, start_tx: Transaction, target_tx: Transaction) -> bool:
        """True if `target_tx` is reachable from `start_tx` along a time-respecting chain."""
        frontier = [(start_tx.destination_account, parse_iso(start_tx.timestamp))]
        seen_tx = {start_tx.transaction_id}
        while frontier:
            acc, t = frontier.pop()
            for nxt in self.adjacency.get(acc, []):
                if nxt.transaction_id in seen_tx or parse_iso(nxt.timestamp) < t:
                    continue
                if nxt.transaction_id == target_tx.transaction_id:
                    return True
                seen_tx.add(nxt.transaction_id)
                frontier.append((nxt.destination_account, parse_iso(nxt.timestamp)))
        return False
