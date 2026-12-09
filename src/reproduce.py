"""Run the entire experiment and regenerate every numeric paper result.

Usage:
    python src/reproduce.py
    python src/reproduce.py --compile-paper
"""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"


def run(command: list[str], label: str, log_parts: list[str]) -> None:
    completed = subprocess.run(
        command, cwd=ROOT, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, check=False,
    )
    section = f"\n===== {label} =====\n$ {' '.join(command)}\n{completed.stdout}"
    log_parts.append(section)
    print(section, end="" if section.endswith("\n") else "\n")
    if completed.returncode != 0:
        (RESULTS / "console_output.txt").write_text("".join(log_parts), encoding="utf-8")
        raise subprocess.CalledProcessError(completed.returncode, command, output=completed.stdout)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--compile-paper", action="store_true",
        help="also compile paper.tex twice with pdflatex after regenerating all results",
    )
    args = parser.parse_args()
    RESULTS.mkdir(exist_ok=True)
    log_parts: list[str] = []

    run([sys.executable, "src/main.py"], "OPTIMIZATION EXPERIMENTS", log_parts)
    run([sys.executable, "src/generate_paper_tables.py"], "PAPER TABLES AND RESULT MACROS", log_parts)
    run([sys.executable, "src/make_graphical_abstract.py"], "GRAPHICAL ABSTRACT", log_parts)

    if args.compile_paper:
        pdflatex = shutil.which("pdflatex")
        if not pdflatex:
            note = "\n===== PDF COMPILATION =====\npdflatex not found; numerical results and graphical abstract were still regenerated.\n"
            log_parts.append(note)
            print(note)
        else:
            for pass_number in (1, 2):
                run(
                    [pdflatex, "-interaction=nonstopmode", "-halt-on-error", "paper.tex"],
                    f"IEEE PAPER COMPILATION (PASS {pass_number})", log_parts,
                )

    (RESULTS / "console_output.txt").write_text("".join(log_parts), encoding="utf-8")
    print(f"\nFull execution log: {RESULTS / 'console_output.txt'}")
    print("All CSV results, LaTeX tables/macros, figures, and graphical abstract have been regenerated.")


if __name__ == "__main__":
    main()
