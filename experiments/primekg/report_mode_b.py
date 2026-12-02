"""Mode B report for the PrimeKG sandbox (the Exp 1 report without the Mode A sections).

Usage:  python -m experiments.primekg.report_mode_b --config configs/primekg.yaml
"""

from __future__ import annotations

from experiments.common import parse_args, setup
from experiments.exp1.analyze import section_mode_b
from kgcoevo.runner import write_json


def main() -> None:
    args = parse_args(__doc__, ["all"])
    ctx = setup(args, "primekg.report_mode_b")
    (ctx.work / "results").mkdir(parents=True, exist_ok=True)
    S: dict = {}
    text = "\n\n".join(["# PrimeKG sandbox: Exp 1 Mode B", section_mode_b(ctx, S, {})])
    (ctx.work / "results" / "exp1_mode_b_report.md").write_text(text + "\n", encoding="utf-8")
    write_json(S, ctx.work / "results" / "exp1_mode_b_summary.json")
    print(text)


if __name__ == "__main__":
    main()
