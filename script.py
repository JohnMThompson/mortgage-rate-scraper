import datetime
import importlib
import os
import re

import mysql.connector
import requests
from bs4 import BeautifulSoup

SOURCE = "Wings"
URL = "https://www.wingscu.com/rates/mortgage-loans"
REQUEST_TIMEOUT_SECONDS = 30
DEFAULT_TABLE_NAME = "daily_rates"

THIRTY_YEAR_FIXED_LABEL = "30 Year"
SEVEN_SIX_ARM_LABEL = "7/6 Month SOFR ARM"


def load_db_config():
    config_values = {
        "host": os.environ.get("MORT_HOST"),
        "user": os.environ.get("MORT_USER"),
        "password": os.environ.get("MORT_PW"),
        "database": os.environ.get("MORT_DB"),
    }

    if all(config_values.values()):
        return config_values

    try:
        config = importlib.import_module("config")
    except ModuleNotFoundError as exc:
        missing = [key for key, value in config_values.items() if not value]
        raise RuntimeError(
            "Database configuration is missing. Set MORT_HOST, MORT_USER, "
            "MORT_PW, and MORT_DB or provide config.py."
        ) from exc

    config_values["host"] = config_values["host"] or getattr(config, "host", None)
    config_values["user"] = config_values["user"] or getattr(config, "user", None)
    config_values["password"] = config_values["password"] or getattr(config, "pw", None)
    config_values["database"] = config_values["database"] or getattr(config, "db", None)

    missing = [key for key, value in config_values.items() if not value]
    if missing:
        raise RuntimeError(
            "Database configuration is incomplete. Missing values for: "
            + ", ".join(missing)
        )

    return config_values


def fetch_page(url):
    response = requests.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.text


def extract_purchase_section(page_html):
    text = BeautifulSoup(page_html, "html.parser").get_text("\n", strip=True)
    start_match = re.search(r"Fixed-Rate Loan\s+Purchase Rate", text, re.IGNORECASE)
    if not start_match:
        raise RuntimeError("Could not find purchase section marker: Fixed-Rate Loan Purchase Rate")

    end_match = re.search(r"Fixed-Rate Loan\s+Refinance Rate", text[start_match.end():], re.IGNORECASE)
    end_index = start_match.end() + end_match.start() if end_match else len(text)

    return text[start_match.start():end_index]


def parse_product(section_text, product_label):
    pattern = re.compile(
        rf"{re.escape(product_label)}\s+"
        r"(?:\^?\{?\d+\}?)?\s*"
        r"(?P<rate>\d+\.\d+)%\s+"
        r"(?P<apr>\d+\.\d+)%\s+"
        r"(?P<points>\d+\.\d+)",
        re.IGNORECASE,
    )
    match = pattern.search(section_text)
    if not match:
        raise RuntimeError(f"Could not find rate row for product: {product_label}")

    return {
        "rate": float(match.group("rate")),
        "apr": float(match.group("apr")),
        "points": float(match.group("points")),
    }


def parse_rates(page_html):
    purchase_section = extract_purchase_section(page_html)
    thirty_year_fixed = parse_product(purchase_section, THIRTY_YEAR_FIXED_LABEL)
    seven_six_arm = parse_product(purchase_section, SEVEN_SIX_ARM_LABEL)

    return {
        "30_year_fixed_rate": thirty_year_fixed["rate"],
        "30_year_fixed_points": thirty_year_fixed["points"],
        "76_month_sofr_arm_rate": seven_six_arm["rate"],
        "76_month_sofr_arm_points": seven_six_arm["points"],
    }


def insert_rates(connection, scraped_at, rates, table_name):
    sql = (
        f"INSERT INTO `{table_name}` "
        "(`source`, `timestamp`, `30_year_fixed_rate`, `30_year_fixed_points`, "
        "`71_arm_rate`, `71_arm_point`, `76_month_sofr_arm_rate`, `76_month_sofr_arm_points`) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"
    )
    values = (
        SOURCE,
        scraped_at,
        rates["30_year_fixed_rate"],
        rates["30_year_fixed_points"],
        None,
        None,
        rates["76_month_sofr_arm_rate"],
        rates["76_month_sofr_arm_points"],
    )

    cursor = connection.cursor()
    try:
        cursor.execute(sql, values)
        connection.commit()
    finally:
        cursor.close()


def main():
    page_html = fetch_page(URL)
    rates = parse_rates(page_html)
    db_config = load_db_config()
    table_name = os.environ.get("MORT_TABLE", DEFAULT_TABLE_NAME)
    connection = mysql.connector.connect(**db_config)

    try:
        insert_rates(connection, datetime.datetime.now(), rates, table_name)
    finally:
        connection.close()


if __name__ == "__main__":
    main()
