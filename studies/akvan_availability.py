"""Study subnet failures in an abstract distributed inference fleet.

This model has no device access, network activity, or executable agent actions.
It evaluates whether each model role still has an available replica after
subnets fail. It does not reproduce the Akvan paper's compromise experiments.
"""

from __future__ import annotations

import argparse
import itertools
import math
import random
from collections.abc import Mapping, Sequence


def place_roles(
    roles: int, subnets: int, replicas: int, *, separate_replicas: bool
) -> dict[str, tuple[int, ...]]:
    """Place abstract coordinator/layer roles across numbered subnets."""
    if roles < 1 or subnets < 1 or replicas < 1:
        raise ValueError("roles, subnets, and replicas must be positive")
    if separate_replicas and replicas > subnets:
        raise ValueError("separated replicas cannot exceed the subnet count")

    placement = {}
    for role in range(roles):
        sites = (
            tuple((role + copy) % subnets for copy in range(replicas))
            if separate_replicas
            else (role % subnets,) * replicas
        )
        placement[f"role_{role:02d}"] = sites
    return placement


def available(placement: Mapping[str, Sequence[int]], failed: set[int]) -> bool:
    """An inference pass is possible if every role has a surviving site."""
    return all(any(site not in failed for site in sites) for sites in placement.values())


def exact_survival(placement: Mapping[str, Sequence[int]], subnets: int, failures: int) -> float:
    """Enumerate every equally likely set of failed subnets."""
    if not 0 <= failures <= subnets:
        raise ValueError("failures must be between zero and the subnet count")
    surviving = sum(
        available(placement, set(failed))
        for failed in itertools.combinations(range(subnets), failures)
    )
    return surviving / math.comb(subnets, failures)


def estimated_survival(
    placement: Mapping[str, Sequence[int]],
    subnets: int,
    failures: int,
    trials: int,
    *,
    seed: int,
) -> float:
    """Independently estimate survival by sampling subnet failures."""
    if trials < 1:
        raise ValueError("trials must be positive")
    rng = random.Random(seed)
    surviving = sum(
        available(placement, set(rng.sample(range(subnets), failures)))
        for _ in range(trials)
    )
    return surviving / trials


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roles", type=int, default=8)
    parser.add_argument("--subnets", type=int, default=6)
    parser.add_argument("--replicas", type=int, default=2)
    parser.add_argument("--trials", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    separated = place_roles(args.roles, args.subnets, args.replicas, separate_replicas=True)
    colocated = place_roles(args.roles, args.subnets, args.replicas, separate_replicas=False)
    print("failed  separated_exact  colocated_exact  separated_sample")
    for failures in range(args.subnets + 1):
        exact = exact_survival(separated, args.subnets, failures)
        same_site = exact_survival(colocated, args.subnets, failures)
        sample = estimated_survival(
            separated, args.subnets, failures, args.trials, seed=args.seed + failures
        )
        print(f"{failures:>6}  {exact:>15.3f}  {same_site:>15.3f}  {sample:>16.3f}")


if __name__ == "__main__":
    main()
