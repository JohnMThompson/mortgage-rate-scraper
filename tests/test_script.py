from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from script import parse_rates


SAMPLE_HTML = """
<html>
  <body>
    <h4>Purchase</h4>
    <div>Fixed-Rate Loan Purchase Rate</div>
    <div>30 Year 6.000% 6.141% 1.0 $350,000 $2,098.43</div>
    <div>20 Year 5.750% 5.935% 1.0 $350,000 $2,457.29</div>
    <div>Adjustable-Rate Loan Purchase Rate</div>
    <div>5/6 Month SOFR ARM<sup>6</sup> 5.000% 5.968% 1.0 $350,000 $1,878.88</div>
    <div>7/6 Month SOFR ARM<sup>7</sup> 5.250% 5.921% 1.0 $350,000 $1,932.71</div>
    <div>10/6 Month SOFR ARM<sup>7</sup> 5.375% 5.850% 1.0 $350,000 $1,959.90</div>
    <div>Fixed-Rate Loan Refinance Rate</div>
    <div>30 Year 6.100% 6.201% 1.0 $350,000 $2,120.00</div>
  </body>
</html>
"""


def test_parse_rates_extracts_purchase_products():
    rates = parse_rates(SAMPLE_HTML)

    assert rates == {
        "30_year_fixed_rate": 6.0,
        "30_year_fixed_points": 1.0,
        "76_month_sofr_arm_rate": 5.25,
        "76_month_sofr_arm_points": 1.0,
    }


def test_parse_rates_handles_split_section_headers():
    html_with_split_headers = SAMPLE_HTML.replace(
        "Fixed-Rate Loan Purchase Rate",
        "Fixed-Rate Loan\nPurchase Rate",
    ).replace(
        "Fixed-Rate Loan Refinance Rate",
        "Fixed-Rate Loan\nRefinance Rate",
    )

    rates = parse_rates(html_with_split_headers)

    assert rates["76_month_sofr_arm_rate"] == 5.25


def test_parse_rates_raises_when_expected_product_is_missing():
    html_without_arm = SAMPLE_HTML.replace("7/6 Month SOFR ARM", "Removed ARM")

    with pytest.raises(RuntimeError, match="7/6 Month SOFR ARM"):
        parse_rates(html_without_arm)
