# Lab 1: Retail Sales Analytics Foundation

> **Level:** Beginner · **Theme:** Core platform fundamentals · **Frontend:** Streamlit in Snowflake dashboard deployed via `snow streamlit deploy`

## Scenario

**Northwind Retail**, a fictional mid-size UK retailer with around 40 stores, runs its reporting from daily CSV exports emailed between teams and stitched together in spreadsheets. Numbers rarely agree, nobody knows which file is the latest, and the finance team waits until Wednesday for Monday's figures.

You have been hired to build the first version of a governed analytics platform on Snowflake. Your job is to land the raw files, model them properly, lock down access, and give the business a dashboard it can trust.

---

## Deliverables & Outcomes

By the end of this lab you will have:

- [ ] A Snowflake account structure with separate **RAW**, **STAGING** and **ANALYTICS** layers
- [ ] Sales, customer, product and store data loaded from **CSV, JSON and Parquet** files
- [ ] Data loaded from both an **internal stage** and an **external cloud storage stage**
- [ ] A **star schema** containing `FACT_SALES` and dimensions for customer, product, store and date
- [ ] A **Type 2 slowly changing dimension** on `DIM_CUSTOMER`
- [ ] A **custom role hierarchy** following least privilege (`LOADER`, `TRANSFORMER`, `ANALYST`)
- [ ] Right-sized **warehouses** with auto-suspend and a **resource monitor**
- [ ] A **dev environment** created with zero-copy cloning
- [ ] A demonstrated recovery using **Time Travel** and `UNDROP`
- [ ] A **Snowsight dashboard** with revenue, top products and store performance
- [ ] A **cost and performance report** comparing warehouse sizes
- [ ] Setup and teardown SQL scripts in `sql/`

### Skills You Can Demonstrate Afterwards

- Explaining Snowflake's architecture (storage, compute, cloud services) to a customer
- Designing a dimensional model and justifying it
- Designing RBAC that a security team would approve
- Reasoning about credit consumption and warehouse sizing

---

## Topics & Technology

| Category            | Topics                                                                                                                                                                   |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Architecture**    | Storage/compute separation, cloud services layer, micro-partitions, result / warehouse / metadata caches                                                                 |
| **Compute**         | Virtual warehouses, sizing, auto-suspend/resume, resource monitors, `WAREHOUSE_METERING_HISTORY`                                                                         |
| **Objects**         | Databases, schemas, tables (permanent, transient, temporary), views                                                                                                      |
| **Ingestion**       | Internal & external stages, storage integrations, file formats, `PUT`, `COPY INTO`, `VALIDATION_MODE`, `ON_ERROR`, `INFER_SCHEMA`, `MATCH_BY_COLUMN_NAME`, load metadata |
| **Semi-structured** | `VARIANT`, dot and bracket notation, `FLATTEN`, `LATERAL`, casting                                                                                                       |
| **Modelling**       | Kimball star schema, surrogate keys, date dimension, SCD Type 2 with `MERGE`                                                                                             |
| **Security**        | System roles, custom roles, role hierarchy, privileges, future grants, ownership                                                                                         |
| **Data protection** | Time Travel, `AT` / `BEFORE`, `UNDROP`, Fail-safe, data retention                                                                                                        |
| **Environments**    | Zero-copy cloning                                                                                                                                                        |
| **Consumption**     | Snowsight worksheets, charts, dashboards                                                                                                                                 |
| **Tools**           | Snowsight, Snowflake CLI (`snow`), Git                                                                                                                                   |

---

## Step-by-Step Guide

> This lab is **self-directed**. Each step tells you _what_ to achieve and _what to research_, not exactly how to do it. Use the Snowflake documentation, Quickstarts and experimentation. Each step ends with a **"Done when"** check so you can verify your work.

### Step 0: Prepare Your Environment

**Goal:** Get a working account and tooling.

- [x] Sign up for a Snowflake trial (Enterprise edition, on the cloud and region of your choice).
- [x] Install and configure the Snowflake CLI, and create a named connection.
- [x] Create a Git repo for this lab with `sql/`, `data/` and `docs/` folders.

**Research:** Snowflake editions, account identifiers, Snowflake CLI connection config, key-pair authentication.

- [x] **Done when:** `snow sql -q "SELECT CURRENT_ACCOUNT()"` works from your terminal.

---

### Step 1: Understand the Architecture

**Goal:** Be able to explain Snowflake's architecture before you build on it.

- [x] Read about the three layers: storage, compute and cloud services.
- [x] Learn what a micro-partition is and why Snowflake does not use indexes.
- [x] Learn the three caches and when each one is used.

**Research:** Snowflake key concepts and architecture, micro-partitions and data clustering, query caching.

- [x] **Done when:** You can draw the architecture on a whiteboard and explain it in five minutes. Add your diagram to `docs/`.

---

### Step 2: Generate the Source Data

**Goal:** Create realistic, deliberately messy source files that give every later step something real to work with.

#### Volumes at a Glance

| File                 | Format        | Rows                         | Load method                     |
| -------------------- | ------------- | ---------------------------- | ------------------------------- |
| `stores.csv`         | CSV           | 40                           | Internal stage (Step 5)         |
| `products.parquet`   | Parquet       | ~500                         | External stage, `INFER_SCHEMA`  |
| `customers.json`     | JSON (NDJSON) | ~10,000                      | External stage, `VARIANT`       |
| `customers_v2.json`  | JSON (NDJSON) | ~10,300                      | External stage (SCD2 in Step 8) |
| `sales_YYYYMMDD.csv` | CSV           | ~15–20k per day, 7 daily files | Internal stage (Step 5)       |

That gives 100–140k sales rows in total.

#### `stores.csv` (the clean reference file)

| Field          | Type   | Example           | Notes                                             |
| -------------- | ------ | ----------------- | ------------------------------------------------- |
| `store_id`     | int    | `101`             | Natural key, 101–140 · `random_int` (or a simple counter) |
| `store_name`   | string | `Northwind Leeds` | `"Northwind " + city`                             |
| `city`         | string | `Leeds`           | ~15 UK cities, several stores in London · `random_element` from your own city list (`city` gives random, non-real towns) |
| `region`       | string | `North`           | 4–5 regions · `random_element`                    |
| `postcode`     | string | `LS1 4AP`         | `postcode`                                        |
| `store_format` | string | `High Street`     | `High Street` / `Retail Park` / `Outlet` · `random_element` |
| `opened_date`  | date   | `2015-03-14`      | ISO format · `date_between`                       |
| `sq_ft`        | int    | `12000`           | `random_int`                                      |
| `manager_name` | string | `Sarah Khan`      | `name`                                            |

**Defects:** none. One clean file gives you a baseline for comparison.

#### `products.parquet` (typed, schema-on-file)

| Field          | Type          | Example            | Notes                         |
| -------------- | ------------- | ------------------ | ----------------------------- |
| `product_id`   | string        | `SKU-000123`       | Natural key · `bothify` (`'SKU-######'`) via `unique` |
| `product_name` | string        | `Oak Bedside Table` | `random_element` (adjective) + `random_element` (noun) from your own lists |
| `category`     | string        | `Furniture`        | 6–8 categories · `random_element` |
| `subcategory`  | string        | `Bedroom`          | 3–5 per category · `random_element` |
| `brand`        | string        | `Hartwell`         | ~30 brands · `last_name` (or `company`) |
| `unit_cost`    | decimal(10,2) | `45.00`            | `pydecimal`                   |
| `list_price`   | decimal(10,2) | `89.99`            | Typically 1.3–2.5× cost · derived from `unit_cost` |
| `is_active`    | boolean       | `true`             | ~5% false (discontinued) · `boolean` (`chance_of_getting_true=95`) |
| `launch_date`  | date          | `2022-09-01`       | `date_between`                |

**Defects:**
- ~1% of rows with a null `category`
- 2–3 products where `list_price < unit_cost` (a business-rule violation to catch)

#### `customers.json` (nested, semi-structured)

One JSON object per line (NDJSON):

```json
{
  "customer_id": "C000123",
  "first_name": "Amelia",
  "last_name": "Patel",
  "email": "amelia.patel@example.com",
  "date_of_birth": "1988-04-12",
  "signup_date": "2021-06-30",
  "loyalty": { "tier": "Gold", "points": 4210 },
  "preferences": { "marketing_opt_in": true, "channels": ["email", "sms"] },
  "addresses": [
    { "type": "home", "line1": "12 Elm Road", "city": "Leeds", "postcode": "LS6 2AB", "is_primary": true },
    { "type": "work", "line1": "1 City Square", "city": "Leeds", "postcode": "LS1 2ES", "is_primary": false }
  ]
}
```

| Field                  | Notes                                                                        |
| ---------------------- | ---------------------------------------------------------------------------- |
| `customer_id`          | Natural key · `bothify` (`'C######'`) via `unique`                           |
| `first_name` / `last_name` | `first_name` / `last_name`                                               |
| `email`                | `email`                                                                      |
| `date_of_birth`        | `date_of_birth`                                                              |
| `signup_date`          | `date_between`                                                               |
| `loyalty`              | A nested object: practise dot notation (`v:loyalty.tier`) · tier: `random_element`, points: `random_int` |
| `preferences`          | `marketing_opt_in`: `boolean`                                                |
| `preferences.channels` | An array: practise `FLATTEN` · `random_elements` (`unique=True`)             |
| `addresses`            | An array of 1–3 objects: practise `LATERAL FLATTEN` and picking the primary · `street_address`, `city`, `postcode` |

**Defects:**
- ~2% missing `email`
- ~1% with dates in the wrong format (`12/04/1988` instead of ISO)
- ~0.5% exact duplicate records
- A handful with no `addresses` array at all
- Some optional keys missing entirely (e.g. no `preferences`), which tests null handling on `VARIANT`

#### `customers_v2.json` (the SCD2 driver)

The same structure as `customers.json`, representing a snapshot taken a week later:
- **~5% of existing customers change their primary address** (new city and postcode). These drive SCD Type 2.
- **~2% change loyalty tier.** Decide whether that's Type 1 (overwrite) or Type 2 (history), and document why.
- **~300 new customers** appear.
- **No deletions.** Optionally add `status: "closed"` on a few records to discuss soft deletes.

#### `sales_YYYYMMDD.csv` (the fact source)

Seven files (e.g. `sales_20260101.csv` to `sales_20260107.csv`), **one row per order line**:

| Field            | Type      | Example            | Notes                                                   |
| ---------------- | --------- | ------------------ | ------------------------------------------------------- |
| `transaction_id` | string    | `T20260101-000045` | Order-level ID · date prefix + `numerify` (`'######'`) or a counter |
| `line_number`    | int       | `1`                | 1–5 lines per transaction · `random_int` for line count |
| `transaction_ts` | timestamp | `2026-01-01 14:32:10` | Store opening hours, with busier weekends · `date_time_between` |
| `store_id`       | int       | `112`              | FK → stores · `random_elements` with weights (busier London stores) |
| `customer_id`    | string    | `C000123`          | FK → customers, **~30% null** (anonymous/guest purchase) · `random_element` + `boolean` for the null |
| `product_id`     | string    | `SKU-000123`       | FK → products · numpy `zipf` / `pareto` for skew (Faker has no skewed sampler) |
| `quantity`       | int       | `2`                | Mostly 1–3 · `random_elements` with weights |
| `unit_price`     | decimal   | `89.99`            | Usually the `list_price`, sometimes discounted · derived from products |
| `discount_pct`   | decimal   | `0.10`             | 0–30%, mostly 0 · `random_elements` with weights |
| `payment_method` | string    | `card`             | `card` / `cash` / `mobile` / `gift_card` · `random_element` |
| `channel`        | string    | `in_store`         | `in_store` / `click_and_collect` · `random_element` |

**Realism:** use a skewed product popularity distribution (Pareto/Zipf) so "top 10 products" is meaningful. Make a couple of London stores much busier than the rest, and give each day a slightly different volume.

**Defects:**
- ~0.5% duplicated rows (the same `transaction_id` + `line_number`) → deduplicate with `QUALIFY ROW_NUMBER()`
- ~0.2% unparseable timestamps (`2026-13-01`, `N/A`) → `TRY_TO_TIMESTAMP`
- ~0.1% with a `product_id` that doesn't exist (an orphan FK) → an "unknown" dimension member, or reject
- A few rows with negative `quantity` → are these refunds or errors? Decide and document.
- **2–3 malformed lines** (wrong column count, an unescaped comma in a field) → `ON_ERROR` / `VALIDATION_MODE`
- **One file with a different column order or an extra column** (simulating a source-system change) → a schema-drift discussion

#### Relationships (Your Future Star Schema)

```
stores (40) ─────┐
products (500) ──┼──< sales lines (100k+) >── customers (10k, nullable FK)
date (generated)─┘
```

The fact grain is **one row per transaction line**.

#### Tasks

- [ ] Write `data/generate.py` using `Faker('en_GB')`, `numpy` for distributions, `pandas` + `pyarrow` for Parquet, and `json` for NDJSON.
- [ ] Use a fixed seed (`Faker.seed()` and `numpy.random.default_rng(seed)`) so the data is reproducible.
- [ ] Generate in dependency order: stores → products → customers → customers_v2 → sales. Sales must sample IDs that exist; inject the orphans deliberately.
- [ ] Keep defect rates as config values at the top of the script.
- [ ] Write `docs/data_defects.md` listing every deliberate defect and its expected count, so that in Step 7 you can prove your cleaning caught exactly those.
- [ ] Commit the generator; add `data/output/` to `.gitignore`.

**Research:** Faker (`en_GB` locale), numpy random distributions (Zipf/Pareto), pandas + pyarrow for Parquet, NDJSON, TPC-H schema (as an alternative source).

- [ ] **Done when:** All five file types exist, the row counts are roughly as specified, and `docs/data_defects.md` lists the expected issues with counts.

---

### Step 3: Design the Account Structure & Compute

**Goal:** Lay out databases, schemas and warehouses with intent.

- [ ] Create the `RAW`, `STAGING` and `ANALYTICS` databases (or schemas), and write down why you chose one approach over the other.
- [ ] Create separate warehouses for loading, transformation and BI. Decide sizes and auto-suspend values, and document your reasoning.
- [ ] Create a resource monitor with notify and suspend thresholds.

**Research:** Warehouse sizes and credit consumption, auto-suspend best practices, resource monitors, transient vs permanent tables (and the effect on Fail-safe costs).

- [ ] **Done when:** `SHOW WAREHOUSES` shows three warehouses with auto-suspend configured, and a resource monitor is attached.

---

### Step 4: Build the Role Hierarchy

**Goal:** Implement least-privilege RBAC _before_ loading data.

- [ ] Design roles: `LOADER` (writes to RAW), `TRANSFORMER` (reads RAW, writes STAGING and ANALYTICS), `ANALYST` (reads ANALYTICS only), and a `PLATFORM_ADMIN`.
- [ ] Roll the custom roles up to `SYSADMIN` and understand why that matters.
- [ ] Use future grants so new tables inherit permissions.
- [ ] Create a test user for each role.

**Research:** Access control overview, system-defined roles, role hierarchy and inheritance, future grants, "access roles vs functional roles", why you shouldn't build with `ACCOUNTADMIN`.

- [ ] **Done when:** Logged in as `ANALYST`, you get a permission error querying RAW. Draw the hierarchy diagram into `docs/`.

---

### Step 5: Load Data from an Internal Stage

**Goal:** Land the CSV files.

- [ ] Create a named file format for the CSVs.
- [ ] Create an internal stage and upload the files with `PUT` (via the CLI).
- [ ] Use `COPY INTO` with `VALIDATION_MODE` first to see the errors, then load with an `ON_ERROR` strategy of your choice.
- [ ] Query the load history to see which files loaded and which rows were rejected.
- [ ] Re-run `COPY INTO` and observe what happens. Find out why the files aren't loaded twice.

**Research:** Stages (user, table, named), `PUT`, `COPY INTO <table>`, file formats, load metadata (64-day retention), `COPY_HISTORY`, `VALIDATE`.

- [ ] **Done when:** Raw sales are loaded, rejected rows are captured or explained, and re-runs are idempotent.

---

### Step 6: Load Data from an External Stage

**Goal:** Load directly from cloud storage, the way an enterprise would.

- [ ] Upload the JSON and Parquet files to S3, Azure Blob or GCS.
- [ ] Create a **storage integration** (not embedded credentials) and an external stage.
- [ ] Use `INFER_SCHEMA` to generate the Parquet table definition, then load with `MATCH_BY_COLUMN_NAME`.
- [ ] Load the JSON into a `VARIANT` column.

**Research:** Storage integrations and the cloud IAM trust set-up, external stages, `INFER_SCHEMA`, `USING TEMPLATE`, why storage integrations beat access keys.

- [ ] **Done when:** Products and customers are in RAW, loaded via an integration with no secrets stored in SQL.

---

### Step 7: Work with Semi-Structured Data

**Goal:** Turn nested JSON into relational tables.

- [ ] Query the customer `VARIANT` with dot and bracket notation.
- [ ] Use `LATERAL FLATTEN` to explode address arrays.
- [ ] Cast values to proper types and build clean STAGING tables.
- [ ] Clean the sales data: deduplicate, fix dates and handle nulls.

**Research:** Querying semi-structured data, `FLATTEN`, `TRY_CAST` / `TRY_TO_DATE`, `QUALIFY` with `ROW_NUMBER()` for deduplication.

- [ ] **Done when:** STAGING contains clean, typed and deduplicated tables with no `VARIANT` columns.

---

### Step 8: Build the Star Schema

**Goal:** Model the data for analytics.

- [ ] Design the star schema on paper first: grain of the fact, dimensions, surrogate keys.
- [ ] Build `DIM_DATE` by generating rows (no source file).
- [ ] Build `DIM_PRODUCT`, `DIM_STORE` and `DIM_CUSTOMER`, then `FACT_SALES` with surrogate-key lookups.
- [ ] Implement **SCD Type 2** on `DIM_CUSTOMER` using `MERGE` with your second customers file (effective dates and a current flag).

**Research:** Kimball dimensional modelling, fact grain, surrogate keys (sequences vs hashes), `GENERATOR` and `SEQ4()`, `MERGE`, SCD Types 1, 2 and 3.

- [ ] **Done when:** A customer who moved has two rows in `DIM_CUSTOMER`, and historic sales join to the _old_ address. Add an ERD to `docs/`.

---

### Step 9: Protect & Clone

**Goal:** Prove you can recover from mistakes and spin up environments for free.

- [ ] Clone the `ANALYTICS` database to `ANALYTICS_DEV`. Check the storage used, then change some data in the clone.
- [ ] "Accidentally" `DELETE` rows from `FACT_SALES`, then recover them with Time Travel (`AT` / `BEFORE` with a query ID).
- [ ] `DROP` a table and `UNDROP` it.
- [ ] Set different retention periods on different objects and explain the cost trade-off.

**Research:** Zero-copy cloning (what is and isn't cloned, including grants), Time Travel, `DATA_RETENTION_TIME_IN_DAYS`, Fail-safe, storage costs of clones over time.

- [ ] **Done when:** You have documented a delete-and-recover run and a clone that used near-zero additional storage at creation.

---

### Step 10: Performance & Cost Experiments

**Goal:** Understand how Snowflake behaves under load and what it costs.

- [ ] Run the same heavy analytical query on XS, S and M warehouses, and record runtime and credits.
- [ ] Run it twice and observe the result cache. Disable the cache (`USE_CACHED_RESULT`) and compare.
- [ ] Open the **Query Profile** and identify the most expensive operator and how much partition pruning happened.
- [ ] Query `WAREHOUSE_METERING_HISTORY` and `QUERY_HISTORY` to build a cost table.

**Research:** Query Profile, partition pruning, result caching, scaling up vs scaling out, `ACCOUNT_USAGE` vs `INFORMATION_SCHEMA` (and the latency difference).

- [ ] **Done when:** You have a chart of cost against runtime by warehouse size and can explain when to scale up.

---

### Step 11: Build the Dashboard

**Goal:** Give the business something it can use.

- [ ] As `ANALYST`, build Snowsight worksheets for total revenue, revenue by day, top 10 products, store league table and revenue by customer region.
- [ ] Combine them into a Snowsight dashboard with filters (date range, store).
- [ ] Optional: create reporting views in a dedicated schema so analysts never touch the base tables.

**Research:** Snowsight charts and dashboards, dashboard filters, secure vs standard views.

- [ ] **Done when:** A working dashboard runs on the BI warehouse under the `ANALYST` role. Add screenshots to `docs/`.

---

### Step 12: Automate & Tear Down

**Goal:** Make the lab reproducible.

- [ ] Consolidate everything into ordered scripts (`sql/01_setup.sql` … `sql/99_teardown.sql`).
- [ ] Run them end to end from the Snowflake CLI on a clean account.
- [ ] Record the total credits the lab consumed.

**Research:** Snowflake CLI `snow sql -f`, idempotent DDL (`CREATE OR REPLACE`, `IF NOT EXISTS`, `CREATE OR ALTER`).

- [ ] **Done when:** One command builds the whole lab, and one command removes it.

---

## End-State Architecture

```mermaid
flowchart LR
    subgraph SRC["Source Files"]
        CSV["sales_*.csv<br/>stores.csv"]
        JSON["customers.json"]
        PQ["products.parquet"]
    end

    subgraph CLOUD["Cloud Storage<br/>(S3 / Azure / GCS)"]
        BUCKET[("Bucket")]
    end

    subgraph SF["Snowflake Account"]
        direction LR

        subgraph STAGES["Stages"]
            INT["Internal Stage<br/>(PUT)"]
            EXT["External Stage<br/>(Storage Integration)"]
        end

        subgraph RAW["RAW DB"]
            R1["raw_sales"]
            R2["raw_customers<br/>(VARIANT)"]
            R3["raw_products"]
            R4["raw_stores"]
        end

        subgraph STG["STAGING DB"]
            S1["Cleaned, typed,<br/>deduplicated tables"]
        end

        subgraph ANL["ANALYTICS DB"]
            F["FACT_SALES"]
            D1["DIM_CUSTOMER<br/>(SCD2)"]
            D2["DIM_PRODUCT"]
            D3["DIM_STORE"]
            D4["DIM_DATE"]
            V["Reporting Views"]
        end

        DEV["ANALYTICS_DEV<br/>(Zero-Copy Clone)"]

        subgraph WH["Virtual Warehouses"]
            W1["LOAD_WH"]
            W2["TRANSFORM_WH"]
            W3["BI_WH"]
            RM["Resource Monitor"]
        end
    end

    D
```
