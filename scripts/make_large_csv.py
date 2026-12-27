"""Makes a large CSV for testing (R7) by copying a sample file several times.

    python scripts/make_large_csv.py ../retail_payment_plan_masked.csv large_plan.csv 9

Each copy gets its own loan numbers (LOAN_0_012737, LOAN_1_012737, ...), so no
loan is repeated. Use the same number of copies for the credit and payment plan
files, so that every installment still has its loan.
"""

import sys

if len(sys.argv) != 4:
    sys.exit("usage: python scripts/make_large_csv.py INPUT.csv OUTPUT.csv COPIES")

input_path, output_path, copies = sys.argv[1], sys.argv[2], int(sys.argv[3])

with open(output_path, "w", encoding="utf-8") as output:
    for copy in range(copies):
        with open(input_path, encoding="utf-8") as sample:
            header = next(sample)
            if copy == 0:
                output.write(header)
            for line in sample:
                output.write(line.replace("LOAN_", f"LOAN_{copy}_", 1))
