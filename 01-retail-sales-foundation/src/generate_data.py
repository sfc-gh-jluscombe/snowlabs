"""Generate the Northwind Retail source files for Lab 1.

Writes to data/output/:
    stores.csv, products.parquet, customers.json, customers_v2.json,
    sales_YYYYMMDD.csv (one per day)

and writes docs/data_defects.md listing every deliberate defect with its count.

Run from the lab root:  uv run src/generate_data.py
"""

import copy
import csv
import json
import random
from collections import OrderedDict
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from faker import Faker

# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------
SEED = 42

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "data" / "output"
DEFECTS_DOC = ROOT / "docs" / "data_defects.md"

NUM_STORES = 40
NUM_LONDON_STORES = 6
NUM_PRODUCTS = 500
NUM_BRANDS = 30
NUM_CUSTOMERS = 10_000
NUM_NEW_CUSTOMERS_V2 = 300

SALES_START = date(2026, 1, 1)
SALES_DAYS = 7
SALES_LINES_PER_DAY = (15_000, 20_000)
WEEKEND_UPLIFT = 1.15
OPENING_HOURS = (9, 21)

# Products
PRODUCT_NULL_CATEGORY_RATE = 0.01
PRODUCT_PRICE_BELOW_COST_COUNT = 3
PRODUCT_INACTIVE_RATE = 0.05

# Customers
CUSTOMER_MISSING_EMAIL_RATE = 0.02
CUSTOMER_BAD_DATE_RATE = 0.01
CUSTOMER_DUPLICATE_RATE = 0.005
CUSTOMER_NO_ADDRESS_COUNT = 10
CUSTOMER_NO_PREFERENCES_RATE = 0.03

# Customers v2 changes
V2_ADDRESS_CHANGE_RATE = 0.05
V2_TIER_CHANGE_RATE = 0.02
V2_CLOSED_COUNT = 15

# Sales
SALES_GUEST_RATE = 0.30
SALES_DUPLICATE_RATE = 0.005
SALES_BAD_TIMESTAMP_RATE = 0.002
SALES_ORPHAN_PRODUCT_RATE = 0.001
SALES_NEGATIVE_QTY_COUNT = 20
SALES_ZIPF_EXPONENT = 1.1
SALES_DRIFT_DAY = SALES_DAYS  # this day's file gets a new column and new order

# --------------------------------------------------------------------------
# Reference lists
# --------------------------------------------------------------------------
cities = [
    "London", "Leeds", "Northampton", "Bristol", "Brighton",
    "Manchester", "Birmingham", "Liverpool", "Sheffield", "Newcastle",
    "Nottingham", "Leicester", "Coventry", "Bradford", "Hull",
    "Stoke-on-Trent", "Wolverhampton", "Derby", "Southampton", "Portsmouth",
    "Plymouth", "Reading", "Milton Keynes", "Oxford", "Cambridge",
    "Norwich", "Exeter", "Bath", "York", "Chester",
    "Lincoln", "Peterborough", "Ipswich", "Colchester", "Canterbury",
    "Glasgow", "Edinburgh", "Aberdeen", "Dundee", "Cardiff",
    "Swansea", "Newport", "Belfast", "Carlisle", "Durham",
]

regions = {
    "London": ["London"],
    "South": [
        "Brighton", "Bristol", "Southampton", "Portsmouth", "Plymouth", "Reading",
        "Oxford", "Exeter", "Bath", "Canterbury",
    ],
    "Midlands & East": [
        "Northampton", "Birmingham", "Nottingham", "Leicester", "Coventry",
        "Stoke-on-Trent", "Wolverhampton", "Derby", "Milton Keynes", "Cambridge",
        "Norwich", "Lincoln", "Peterborough", "Ipswich", "Colchester",
    ],
    "North": [
        "Leeds", "Manchester", "Liverpool", "Sheffield", "Newcastle", "Bradford",
        "Hull", "York", "Chester", "Carlisle", "Durham",
    ],
    "Nations": ["Glasgow", "Edinburgh", "Aberdeen", "Dundee", "Cardiff", "Swansea", "Newport", "Belfast"],
}
city_region = {city: region for region, members in regions.items() for city in members}

store_formats = OrderedDict([("High Street", 0.5), ("Retail Park", 0.35), ("Outlet", 0.15)])

catalogue = {
    "Furniture": {
        "Bedroom": ["Bedside Table", "Wardrobe", "Chest of Drawers", "Bed Frame"],
        "Living Room": ["Sofa", "Armchair", "Coffee Table", "Bookcase"],
        "Dining": ["Dining Table", "Dining Chair", "Sideboard"],
        "Office": ["Desk", "Office Chair", "Filing Cabinet"],
    },
    "Kitchen": {
        "Cookware": ["Frying Pan", "Saucepan Set", "Casserole Dish", "Wok"],
        "Appliances": ["Kettle", "Toaster", "Blender", "Coffee Machine"],
        "Tableware": ["Dinner Set", "Mug Set", "Glassware Set"],
    },
    "Home Decor": {
        "Lighting": ["Floor Lamp", "Table Lamp", "Pendant Light"],
        "Wall Art": ["Canvas Print", "Framed Print", "Mirror"],
        "Accessories": ["Vase", "Candle Set", "Photo Frame", "Clock"],
    },
    "Bedding": {
        "Bed Linen": ["Duvet Cover", "Fitted Sheet", "Pillowcase Pair"],
        "Duvets & Pillows": ["Duvet", "Pillow", "Mattress Topper"],
        "Throws": ["Throw", "Blanket", "Cushion"],
    },
    "Bathroom": {
        "Towels": ["Bath Towel", "Hand Towel", "Bath Mat"],
        "Storage": ["Bathroom Cabinet", "Laundry Basket", "Shelf Unit"],
    },
    "Garden": {
        "Garden Furniture": ["Garden Bench", "Patio Set", "Sun Lounger"],
        "Outdoor Living": ["Parasol", "Fire Pit", "Planter", "Outdoor Rug"],
    },
    "Electronics": {
        "Audio": ["Bluetooth Speaker", "Headphones", "Radio"],
        "Smart Home": ["Smart Plug", "Smart Bulb", "Video Doorbell"],
    },
}
category_cost_range = {
    "Furniture": (40, 400), "Kitchen": (5, 120), "Home Decor": (4, 80), "Bedding": (5, 90),
    "Bathroom": (3, 70), "Garden": (15, 300), "Electronics": (8, 150),
}
adjectives = [
    "Oak", "Walnut", "Pine", "Velvet", "Linen", "Rattan", "Marble", "Brass", "Ceramic",
    "Classic", "Modern", "Nordic", "Rustic", "Compact", "Deluxe", "Essential", "Heritage",
]

loyalty_tiers = OrderedDict([("Bronze", 0.5), ("Silver", 0.3), ("Gold", 0.15), ("Platinum", 0.05)])
marketing_channels = ["email", "sms", "post", "push"]
address_types = ["home", "work", "other"]

quantity_weights = OrderedDict([(1, 0.6), (2, 0.25), (3, 0.1), (4, 0.03), (5, 0.02)])
lines_per_txn_weights = OrderedDict([(1, 0.45), (2, 0.25), (3, 0.15), (4, 0.1), (5, 0.05)])
discount_weights = OrderedDict([(0.0, 0.75), (0.05, 0.06), (0.1, 0.08), (0.15, 0.04), (0.2, 0.05), (0.3, 0.02)])
payment_weights = OrderedDict([("card", 0.7), ("mobile", 0.15), ("cash", 0.1), ("gift_card", 0.05)])
channel_weights = OrderedDict([("in_store", 0.85), ("click_and_collect", 0.15)])

SALES_COLUMNS = [
    "transaction_id", "line_number", "transaction_ts", "store_id", "customer_id", "product_id",
    "quantity", "unit_price", "discount_pct", "payment_method", "channel",
]

# --------------------------------------------------------------------------
# Setup
# --------------------------------------------------------------------------
fake = Faker("en_GB")
Faker.seed(SEED)
random.seed(SEED)
rng = np.random.default_rng(SEED)

defects = {}  # section -> list of (description, count)


def pick(weights):
    return fake.random_elements(elements=weights, length=1, use_weighting=True)[0]


def sample_indices(n, rate=None, count=None, exclude=()):
    """Pick distinct row indices for a defect, avoiding rows already used by another defect."""
    pool = [i for i in range(n) if i not in exclude]
    k = count if count is not None else max(1, round(n * rate))
    return set(random.sample(pool, k))


# --------------------------------------------------------------------------
# Stores
# --------------------------------------------------------------------------
def generate_stores():
    store_cities = ["London"] * NUM_LONDON_STORES
    store_cities += random.sample([c for c in cities if c != "London"], NUM_STORES - NUM_LONDON_STORES)

    stores = []
    for i, city in enumerate(store_cities):
        name = f"Northwind {city}"
        if city == "London":
            name = f"Northwind London {fake.random_element(['Oxford Street', 'Westfield', 'Camden', 'Canary Wharf', 'Croydon', 'Stratford', 'Kingston', 'Brent Cross'])}"
        stores.append({
            "store_id": 101 + i,
            "store_name": name,
            "city": city,
            "region": city_region[city],
            "postcode": fake.postcode(),
            "store_format": pick(store_formats),
            "opened_date": fake.date_between(start_date=date(2008, 1, 1), end_date=date(2024, 12, 31)).isoformat(),
            "sq_ft": fake.random_int(min=4_000, max=40_000, step=500),
            "manager_name": fake.name(),
        })

    # London store names must be unique
    seen = set()
    for s in stores:
        while s["store_name"] in seen:
            s["store_name"] = f"Northwind London {fake.street_name()}"
        seen.add(s["store_name"])

    pd.DataFrame(stores).to_csv(OUTPUT_DIR / "stores.csv", index=False)
    defects["stores.csv"] = [("None — clean baseline file", 0)]
    return stores


# --------------------------------------------------------------------------
# Products
# --------------------------------------------------------------------------
def generate_products():
    brands = list({fake.last_name() for _ in range(NUM_BRANDS * 3)})[:NUM_BRANDS]
    subcats = [(cat, sub) for cat, subs in catalogue.items() for sub in subs]

    products, names_seen = [], set()
    for i in range(NUM_PRODUCTS):
        category, subcategory = random.choice(subcats)
        name = f"{fake.random_element(adjectives)} {fake.random_element(catalogue[category][subcategory])}"
        while name in names_seen:
            name = f"{fake.random_element(adjectives)} {name}"
        names_seen.add(name)

        lo, hi = category_cost_range[category]
        unit_cost = fake.pydecimal(min_value=lo, max_value=hi, right_digits=2)
        markup = Decimal(str(round(random.uniform(1.3, 2.5), 2)))
        list_price = (unit_cost * markup).quantize(Decimal("0.01")) - Decimal("0.01")

        products.append({
            "product_id": f"SKU-{i + 1:06d}",
            "product_name": name,
            "category": category,
            "subcategory": subcategory,
            "brand": fake.random_element(brands),
            "unit_cost": unit_cost,
            "list_price": list_price,
            "is_active": fake.boolean(chance_of_getting_true=int((1 - PRODUCT_INACTIVE_RATE) * 100)),
            "launch_date": fake.date_between(start_date=date(2019, 1, 1), end_date=date(2025, 12, 31)),
        })

    # Defects
    null_cat = sample_indices(NUM_PRODUCTS, rate=PRODUCT_NULL_CATEGORY_RATE)
    for i in null_cat:
        products[i]["category"] = None
    below_cost = sample_indices(NUM_PRODUCTS, count=PRODUCT_PRICE_BELOW_COST_COUNT, exclude=null_cat)
    for i in below_cost:
        products[i]["list_price"] = (products[i]["unit_cost"] * Decimal("0.8")).quantize(Decimal("0.01"))

    schema = pa.schema([
        ("product_id", pa.string()),
        ("product_name", pa.string()),
        ("category", pa.string()),
        ("subcategory", pa.string()),
        ("brand", pa.string()),
        ("unit_cost", pa.decimal128(10, 2)),
        ("list_price", pa.decimal128(10, 2)),
        ("is_active", pa.bool_()),
        ("launch_date", pa.date32()),
    ])
    pq.write_table(pa.Table.from_pylist(products, schema=schema), OUTPUT_DIR / "products.parquet")

    defects["products.parquet"] = [
        ("Null `category`", len(null_cat)),
        ("`list_price` < `unit_cost` (business-rule violation)", len(below_cost)),
    ]
    # Downstream (sales) uses the real catalogue, including the defective rows
    return products


# --------------------------------------------------------------------------
# Customers
# --------------------------------------------------------------------------
def make_address(addr_type, is_primary, city=None):
    return {
        "type": addr_type,
        "line1": fake.street_address().replace("\n", ", "),
        "city": city or fake.random_element(cities),
        "postcode": fake.postcode(),
        "is_primary": is_primary,
    }


def make_customer(n):
    first, last = fake.first_name(), fake.last_name()
    num_addresses = fake.random_element(OrderedDict([(1, 0.6), (2, 0.3), (3, 0.1)]))
    types = ["home"] + random.sample(address_types[1:], num_addresses - 1)
    return {
        "customer_id": f"C{n:06d}",
        "first_name": first,
        "last_name": last,
        "email": f"{first}.{last}{fake.random_int(1, 999)}@{fake.free_email_domain()}".lower(),
        "date_of_birth": fake.date_of_birth(minimum_age=18, maximum_age=85).isoformat(),
        "signup_date": fake.date_between(start_date=date(2018, 1, 1), end_date=date(2025, 12, 31)).isoformat(),
        "loyalty": {"tier": pick(loyalty_tiers), "points": fake.random_int(0, 15_000)},
        "preferences": {
            "marketing_opt_in": fake.boolean(chance_of_getting_true=60),
            "channels": fake.random_elements(marketing_channels, length=fake.random_int(0, 3), unique=True),
        },
        "addresses": [make_address(t, i == 0) for i, t in enumerate(types)],
    }


def inject_customer_defects(records, label):
    n = len(records)
    used = set()
    no_email = sample_indices(n, rate=CUSTOMER_MISSING_EMAIL_RATE)
    used |= no_email
    bad_date = sample_indices(n, rate=CUSTOMER_BAD_DATE_RATE, exclude=used)
    used |= bad_date
    no_addr = sample_indices(n, count=CUSTOMER_NO_ADDRESS_COUNT, exclude=used)
    used |= no_addr
    no_prefs = sample_indices(n, rate=CUSTOMER_NO_PREFERENCES_RATE, exclude=used)
    used |= no_prefs

    for i in no_email:
        del records[i]["email"]
    for i in bad_date:
        dob = date.fromisoformat(records[i]["date_of_birth"])
        records[i]["date_of_birth"] = dob.strftime("%d/%m/%Y")
    for i in no_addr:
        del records[i]["addresses"]
    for i in no_prefs:
        del records[i]["preferences"]

    dupes = sample_indices(n, rate=CUSTOMER_DUPLICATE_RATE, exclude=used)
    out = records + [copy.deepcopy(records[i]) for i in sorted(dupes)]
    random.shuffle(out)

    defects[label] = [
        ("Missing `email` key", len(no_email)),
        ("`date_of_birth` in DD/MM/YYYY instead of ISO", len(bad_date)),
        ("No `addresses` array", len(no_addr)),
        ("No `preferences` object", len(no_prefs)),
        ("Exact duplicate records (extra copies)", len(dupes)),
    ]
    return out


def write_ndjson(records, path):
    with open(path, "w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")


def generate_customers():
    base = [make_customer(n) for n in range(1, NUM_CUSTOMERS + 1)]

    # --- v2: the same customers one week later ---
    v2 = copy.deepcopy(base)
    n = len(v2)
    movers = sample_indices(n, rate=V2_ADDRESS_CHANGE_RATE)
    tier_changers = sample_indices(n, rate=V2_TIER_CHANGE_RATE, exclude=movers)
    closed = sample_indices(n, count=V2_CLOSED_COUNT, exclude=movers | tier_changers)

    for i in movers:
        old_city = v2[i]["addresses"][0]["city"]
        new_city = fake.random_element([c for c in cities if c != old_city])
        v2[i]["addresses"][0] = make_address("home", True, city=new_city)
    for i in tier_changers:
        current = v2[i]["loyalty"]["tier"]
        v2[i]["loyalty"]["tier"] = fake.random_element([t for t in loyalty_tiers if t != current])
    for i in closed:
        v2[i]["status"] = "closed"

    v2 += [make_customer(n) for n in range(NUM_CUSTOMERS + 1, NUM_CUSTOMERS + NUM_NEW_CUSTOMERS_V2 + 1)]

    v1_out = inject_customer_defects(copy.deepcopy(base), "customers.json")
    v2_out = inject_customer_defects(v2, "customers_v2.json")
    defects["customers_v2.json"] = [
        ("SCD2 change: primary address moved to a new city", len(movers)),
        ("Loyalty tier changed (decide Type 1 vs Type 2)", len(tier_changers)),
        ("`status: \"closed\"` added (soft delete)", len(closed)),
        ("New customers not in v1", NUM_NEW_CUSTOMERS_V2),
    ] + defects["customers_v2.json"]

    write_ndjson(v1_out, OUTPUT_DIR / "customers.json")
    write_ndjson(v2_out, OUTPUT_DIR / "customers_v2.json")
    return [c["customer_id"] for c in base]


# --------------------------------------------------------------------------
# Sales
# --------------------------------------------------------------------------
def generate_sales(stores, products, customer_ids):
    store_ids = [s["store_id"] for s in stores]
    store_w = np.array([3.0 if s["city"] == "London" else 1.0 for s in stores])
    store_w /= store_w.sum()

    # Zipf popularity over a shuffled ranking so the best sellers aren't just the lowest SKUs
    ranked = random.sample(products, len(products))
    product_w = 1 / np.arange(1, len(ranked) + 1) ** SALES_ZIPF_EXPONENT
    product_w /= product_w.sum()

    rows = []
    for d in range(SALES_DAYS):
        day = SALES_START + timedelta(days=d)
        target = random.randint(*SALES_LINES_PER_DAY)
        if day.weekday() >= 5:
            target = int(target * WEEKEND_UPLIFT)

        open_ts = datetime.combine(day, datetime.min.time()) + timedelta(hours=OPENING_HOURS[0])
        close_ts = datetime.combine(day, datetime.min.time()) + timedelta(hours=OPENING_HOURS[1])

        txn, day_lines = 0, 0
        while day_lines < target:
            txn += 1
            ts = fake.date_time_between(start_date=open_ts, end_date=close_ts)
            store_id = int(rng.choice(store_ids, p=store_w))
            customer_id = None if random.random() < SALES_GUEST_RATE else fake.random_element(customer_ids)
            payment, channel = pick(payment_weights), pick(channel_weights)

            for line in range(1, pick(lines_per_txn_weights) + 1):
                product = ranked[rng.choice(len(ranked), p=product_w)]
                rows.append({
                    "transaction_id": f"T{day:%Y%m%d}-{txn:06d}",
                    "line_number": line,
                    "transaction_ts": ts.strftime("%Y-%m-%d %H:%M:%S"),
                    "store_id": store_id,
                    "customer_id": customer_id,
                    "product_id": product["product_id"],
                    "quantity": pick(quantity_weights),
                    "unit_price": f"{product['list_price']:.2f}",
                    "discount_pct": f"{pick(discount_weights):.2f}",
                    "payment_method": payment,
                    "channel": channel,
                    "_day": day,
                })
                day_lines += 1

    # Defects (on distinct rows)
    n = len(rows)
    used = set()
    bad_ts = sample_indices(n, rate=SALES_BAD_TIMESTAMP_RATE)
    used |= bad_ts
    orphans = sample_indices(n, rate=SALES_ORPHAN_PRODUCT_RATE, exclude=used)
    used |= orphans
    negative = sample_indices(n, count=SALES_NEGATIVE_QTY_COUNT, exclude=used)
    used |= negative

    for i in bad_ts:
        rows[i]["transaction_ts"] = fake.random_element(["2026-13-01 10:15:00", "N/A", "", "01/01/2026 25:61"])
    for i in orphans:
        rows[i]["product_id"] = f"SKU-{fake.random_int(900_000, 999_999):06d}"
    for i in negative:
        rows[i]["quantity"] = -rows[i]["quantity"]

    dupes = sample_indices(n, rate=SALES_DUPLICATE_RATE, exclude=used)
    rows += [dict(rows[i]) for i in sorted(dupes)]

    # Write one file per day
    by_day = {}
    for r in rows:
        by_day.setdefault(r.pop("_day"), []).append(r)

    drift_day = SALES_START + timedelta(days=SALES_DRIFT_DAY - 1)
    drift_columns = ["transaction_id", "line_number", "transaction_ts", "store_id", "product_id",
                     "customer_id", "quantity", "unit_price", "discount_pct", "channel",
                     "payment_method", "loyalty_card_used"]
    malformed = 0

    for day, day_rows in sorted(by_day.items()):
        random.shuffle(day_rows)
        path = OUTPUT_DIR / f"sales_{day:%Y%m%d}.csv"
        columns = SALES_COLUMNS
        if day == drift_day:
            columns = drift_columns
            for r in day_rows:
                r["loyalty_card_used"] = r["customer_id"] is not None and random.random() < 0.7

        with open(path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            for j, r in enumerate(day_rows):
                writer.writerow(r)
                # Two malformed lines on day 2, one on day 4
                if (day - SALES_START).days in (1, 3) and j in (500, 9_000):
                    if (day - SALES_START).days == 3 and j == 9_000:
                        continue
                    if j == 500:
                        # unescaped comma inside a field -> one column too many
                        f.write(f"{r['transaction_id']}-X,1,{r['transaction_ts']},{r['store_id']},,"
                                f"{r['product_id']},1,{r['unit_price']},0.00,card, contactless,in_store\n")
                    else:
                        # truncated line -> too few columns
                        f.write(f"{r['transaction_id']}-Y,1,{r['transaction_ts']},{r['store_id']}\n")
                    malformed += 1

    defects["sales_YYYYMMDD.csv"] = [
        ("Total sales lines (incl. duplicates, excl. malformed)", len(rows)),
        ("Unparseable `transaction_ts` (`2026-13-01`, `N/A`, empty, etc.)", len(bad_ts)),
        ("Orphan `product_id` (not in products)", len(orphans)),
        ("Negative `quantity` (refund or error?)", len(negative)),
        ("Duplicate rows — same `transaction_id` + `line_number` (extra copies)", len(dupes)),
        ("Malformed lines (unescaped comma / too few columns)", malformed),
        (f"Schema drift: `sales_{drift_day:%Y%m%d}.csv` has a different column order + extra `loyalty_card_used`", 1),
        ("Guest purchases (`customer_id` null) — expected, not a defect", sum(r["customer_id"] is None for r in rows)),
    ]
    return by_day


# --------------------------------------------------------------------------
# Defect manifest
# --------------------------------------------------------------------------
def write_defects_doc(by_day):
    lines = [
        "# Data Defect Manifest",
        "",
        f"Generated by `src/generate_data.py` (seed `{SEED}`). Regenerating with the same seed reproduces these counts.",
        "Use this to prove your cleaning in Step 7 catches exactly these issues.",
        "",
        "## Files",
        "",
        "| File | Rows |",
        "| --- | --- |",
    ]
    for path in sorted(OUTPUT_DIR.iterdir()):
        if path.suffix in (".csv", ".json"):
            rows = sum(1 for _ in open(path)) - (1 if path.suffix == ".csv" else 0)
        else:
            rows = len(pd.read_parquet(path))
        lines.append(f"| `{path.name}` | {rows:,} |")

    for section, items in defects.items():
        lines += ["", f"## {section}", "", "| Defect | Count |", "| --- | --- |"]
        lines += [f"| {desc} | {count:,} |" for desc, count in items]

    DEFECTS_DOC.parent.mkdir(parents=True, exist_ok=True)
    DEFECTS_DOC.write_text("\n".join(lines) + "\n")


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stores = generate_stores()
    products = generate_products()
    customer_ids = generate_customers()
    by_day = generate_sales(stores, products, customer_ids)
    write_defects_doc(by_day)
    print(f"Wrote files to {OUTPUT_DIR}")
    print(f"Wrote defect manifest to {DEFECTS_DOC}")


if __name__ == "__main__":
    main()
