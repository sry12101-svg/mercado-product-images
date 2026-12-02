PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS batch (
    batch_id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_date TEXT NOT NULL,
    source_date_name TEXT NOT NULL UNIQUE,
    product_data_dir TEXT NOT NULL,
    original_image_dir TEXT NOT NULL,
    output_dir TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    note TEXT
);

CREATE TABLE IF NOT EXISTS sku_task (
    task_id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL REFERENCES batch(batch_id),
    sku TEXT NOT NULL,
    product_code TEXT,
    product_name TEXT NOT NULL,
    category TEXT,
    barcode TEXT,
    color_style TEXT,
    quantity TEXT,
    package_info TEXT,
    random_shipping INTEGER NOT NULL DEFAULT 0,
    remarks TEXT,
    raw_data_json TEXT NOT NULL,
    status TEXT NOT NULL,
    block_reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(batch_id, sku)
);

CREATE TABLE IF NOT EXISTS source_file (
    source_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES sku_task(task_id),
    source_type TEXT NOT NULL,
    file_name TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_format TEXT,
    image_order INTEGER,
    width INTEGER,
    height INTEGER,
    is_valid INTEGER NOT NULL DEFAULT 1,
    check_result TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(task_id, file_path)
);

CREATE TABLE IF NOT EXISTS image_rule (
    rule_id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    category TEXT NOT NULL,
    rule_type TEXT NOT NULL,
    rule_name TEXT NOT NULL,
    rule_content TEXT NOT NULL,
    source_name TEXT,
    source_url TEXT,
    country_site TEXT,
    queried_at TEXT,
    reviewed_at TEXT,
    checked_at TEXT,
    next_review_month TEXT,
    query_keywords_json TEXT,
    query_result TEXT,
    change_note TEXT,
    rule_data_json TEXT,
    version TEXT NOT NULL,
    status TEXT NOT NULL,
    priority INTEGER NOT NULL,
    UNIQUE(platform, category, rule_name, version)
);

CREATE TABLE IF NOT EXISTS task_rule (
    task_id INTEGER NOT NULL REFERENCES sku_task(task_id),
    rule_id INTEGER NOT NULL REFERENCES image_rule(rule_id),
    PRIMARY KEY(task_id, rule_id)
);

CREATE TABLE IF NOT EXISTS category_prompt (
    prompt_id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,
    image_type TEXT NOT NULL,
    template_name TEXT NOT NULL,
    template_content TEXT NOT NULL,
    version TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(category, image_type, template_name, version)
);

CREATE TABLE IF NOT EXISTS image_plan (
    plan_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES sku_task(task_id),
    image_order INTEGER NOT NULL,
    image_type TEXT NOT NULL,
    requirement TEXT NOT NULL,
    category_prompt_id INTEGER REFERENCES category_prompt(prompt_id),
    evidence_json TEXT NOT NULL,
    missing_info TEXT,
    requires_text INTEGER NOT NULL DEFAULT 0,
    rule_compliant INTEGER NOT NULL DEFAULT 0,
    allowed INTEGER NOT NULL,
    status TEXT NOT NULL,
    review_status TEXT NOT NULL,
    rule_set_hash TEXT,
    rule_checked_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(task_id, image_order)
);

CREATE TABLE IF NOT EXISTS image_plan_source (
    plan_id INTEGER NOT NULL REFERENCES image_plan(plan_id),
    source_id INTEGER NOT NULL REFERENCES source_file(source_id),
    purpose TEXT NOT NULL,
    PRIMARY KEY(plan_id, source_id, purpose)
);

CREATE TABLE IF NOT EXISTS image_plan_rule (
    plan_id INTEGER NOT NULL REFERENCES image_plan(plan_id),
    rule_id INTEGER NOT NULL REFERENCES image_rule(rule_id),
    PRIMARY KEY(plan_id, rule_id)
);

CREATE TABLE IF NOT EXISTS image_rule_application (
    application_id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id INTEGER NOT NULL UNIQUE REFERENCES image_plan(plan_id),
    rule_set_hash TEXT NOT NULL,
    rule_ids_json TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS output_image (
    output_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES sku_task(task_id),
    plan_id INTEGER NOT NULL REFERENCES image_plan(plan_id),
    image_type TEXT,
    image_order INTEGER,
    file_name TEXT NOT NULL,
    file_path TEXT NOT NULL,
    width INTEGER,
    height INTEGER,
    file_format TEXT,
    file_size INTEGER,
    auto_check_result TEXT,
    content_check_result TEXT,
    content_check_json TEXT,
    review_status TEXT NOT NULL,
    review_reason TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    rule_set_hash TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT,
    UNIQUE(plan_id, file_path)
);

CREATE TABLE IF NOT EXISTS review_event (
    review_id INTEGER PRIMARY KEY AUTOINCREMENT,
    output_id INTEGER NOT NULL REFERENCES output_image(output_id),
    result TEXT NOT NULL,
    reason TEXT,
    reviewer TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS process_log (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL REFERENCES batch(batch_id),
    task_id INTEGER REFERENCES sku_task(task_id),
    process_step TEXT NOT NULL,
    result TEXT NOT NULL,
    source_summary TEXT,
    rule_summary TEXT,
    message TEXT,
    created_at TEXT NOT NULL
);

