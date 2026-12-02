from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

try:
    from openpyxl import load_workbook
    from PIL import Image
except ImportError as exc:  # pragma: no cover
    raise RuntimeError("缺少依赖，请安装 openpyxl 和 Pillow。") from exc


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
REQUIRED_HEADERS = {"商品SKU", "商品名称"}


def now_text() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def normalize_date_name(value: str) -> str:
    value = value.strip()
    for pattern in (r"^(\d{4})[-_.](\d{1,2})[-_.](\d{1,2})$",):
        match = re.match(pattern, value)
        if match:
            year, month, day = map(int, match.groups())
            return f"{year:04d}-{month:02d}-{day:02d}"
    raise ValueError(f"日期目录名称无法识别：{value}，应使用YYYY-M-D格式。")


def text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


@dataclass
class ProductRecord:
    sku: str
    product_name: str
    values: dict[str, str]
    workbook: Path
    sheet: str
    row_number: int

    @property
    def product_code(self) -> str:
        return self.values.get("商品编码", "")

    @property
    def barcode(self) -> str:
        return self.values.get("商品条码", "")

    @property
    def description(self) -> str:
        return " ".join(
            filter(None, [self.values.get("短描述", ""), self.values.get("详细描述", "")])
        )

    @property
    def remarks(self) -> str:
        return self.values.get("备注", "")

    def comparable(self) -> str:
        return json.dumps(self.values, ensure_ascii=False, sort_keys=True)


@dataclass
class MatchedTask:
    record: ProductRecord
    category: str
    image_dir: Path | None
    images: list[Path] = field(default_factory=list)
    status: str = "待生图"
    block_reason: str = ""
    category_evidence: list[str] = field(default_factory=list)
    category_conflicts: list[str] = field(default_factory=list)


class Database:
    def __init__(self, path: Path):
        self.path = path.resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        self.connection.executescript(schema)
        # 兼容早期数据库：旧版曾把单SKU提示词写入image_plan.prompt。
        # 该列仅为兼容旧库保留，内容立即清空；新库不再创建此列。
        plan_columns = {
            row["name"] for row in self.connection.execute("PRAGMA table_info(image_plan)")
        }
        if "category_prompt_id" not in plan_columns:
            self.connection.execute("ALTER TABLE image_plan ADD COLUMN category_prompt_id INTEGER")
        if "prompt" in plan_columns:
            self.connection.execute("UPDATE image_plan SET prompt='' WHERE prompt<>''")
        self._ensure_column("image_plan", "requires_text", "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column("image_plan", "rule_compliant", "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column("source_file", "is_valid", "INTEGER NOT NULL DEFAULT 1")
        self._ensure_column("image_rule", "country_site", "TEXT")
        self._ensure_column("image_rule", "queried_at", "TEXT")
        self._ensure_column("image_rule", "reviewed_at", "TEXT")
        self._ensure_column("image_rule", "next_review_month", "TEXT")
        self._ensure_column("image_rule", "query_keywords_json", "TEXT")
        self._ensure_column("image_rule", "query_result", "TEXT")
        self._ensure_column("image_rule", "change_note", "TEXT")
        self._ensure_column("image_rule", "rule_data_json", "TEXT")
        self._ensure_column("image_plan", "rule_set_hash", "TEXT")
        self._ensure_column("image_plan", "rule_checked_at", "TEXT")
        self._ensure_column("output_image", "content_check_result", "TEXT")
        self._ensure_column("output_image", "content_check_json", "TEXT")
        self._ensure_column("output_image", "image_type", "TEXT")
        self._ensure_column("output_image", "image_order", "INTEGER")
        self._ensure_column("output_image", "version", "INTEGER NOT NULL DEFAULT 1")
        self._ensure_column("output_image", "updated_at", "TEXT")
        self._ensure_column("output_image", "rule_set_hash", "TEXT")
        self.connection.commit()

    def _ensure_column(self, table: str, column: str, declaration: str) -> None:
        columns = {
            row["name"] for row in self.connection.execute(f"PRAGMA table_info({table})")
        }
        if column not in columns:
            self.connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")

    def close(self) -> None:
        self.connection.commit()
        self.connection.close()

    def upsert_batch(
        self, source_date_name: str, product_data_dir: Path, image_dir: Path, output_dir: Path
    ) -> int:
        timestamp = now_text()
        self.connection.execute(
            """
            INSERT INTO batch(batch_date, source_date_name, product_data_dir, original_image_dir,
                              output_dir, status, created_at, started_at)
            VALUES(?, ?, ?, ?, ?, '处理中', ?, ?)
            ON CONFLICT(source_date_name) DO UPDATE SET
                product_data_dir=excluded.product_data_dir,
                original_image_dir=excluded.original_image_dir,
                output_dir=excluded.output_dir,
                status='处理中', started_at=excluded.started_at, completed_at=NULL
            """,
            (
                normalize_date_name(source_date_name),
                source_date_name,
                str(product_data_dir),
                str(image_dir),
                str(output_dir),
                timestamp,
                timestamp,
            ),
        )
        row = self.connection.execute(
            "SELECT batch_id FROM batch WHERE source_date_name=?", (source_date_name,)
        ).fetchone()
        self.connection.commit()
        return int(row["batch_id"])

    def upsert_task(self, batch_id: int, task: MatchedTask) -> int:
        record = task.record
        timestamp = now_text()
        random_text = " ".join(record.values.values()).lower()
        random_shipping = int(any(word in random_text for word in ("随机", "al azar", "aleatorio")))
        color = record.values.get("颜色", record.values.get("颜色或款式", ""))
        quantity = record.values.get("商品数量", record.values.get("数量", ""))
        package_info = record.values.get("包装信息", record.values.get("包装", ""))
        self.connection.execute(
            """
            INSERT INTO sku_task(batch_id, sku, product_code, product_name, category, barcode,
                color_style, quantity, package_info, random_shipping, remarks, raw_data_json,
                status, block_reason, created_at, updated_at)
            VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(batch_id, sku) DO UPDATE SET
                product_code=excluded.product_code, product_name=excluded.product_name,
                category=excluded.category, barcode=excluded.barcode,
                color_style=excluded.color_style, quantity=excluded.quantity,
                package_info=excluded.package_info, random_shipping=excluded.random_shipping,
                remarks=excluded.remarks, raw_data_json=excluded.raw_data_json,
                status=CASE
                    WHEN excluded.status='已阻塞' THEN excluded.status
                    WHEN sku_task.raw_data_json<>excluded.raw_data_json
                      OR sku_task.category<>excluded.category THEN excluded.status
                    WHEN sku_task.status IN ('生成中','待审核','需重做','已完成','生成失败')
                      THEN sku_task.status
                    ELSE excluded.status END,
                block_reason=CASE
                    WHEN excluded.status='已阻塞' THEN excluded.block_reason
                    WHEN sku_task.status IN ('需重做','生成失败') THEN sku_task.block_reason
                    ELSE NULL END,
                updated_at=excluded.updated_at
            """,
            (
                batch_id,
                record.sku,
                record.product_code,
                record.product_name,
                task.category,
                record.barcode,
                color,
                quantity,
                package_info,
                random_shipping,
                record.remarks,
                json.dumps(record.values, ensure_ascii=False),
                task.status,
                task.block_reason or None,
                timestamp,
                timestamp,
            ),
        )
        row = self.connection.execute(
            "SELECT task_id, status, block_reason FROM sku_task WHERE batch_id=? AND sku=?",
            (batch_id, record.sku),
        ).fetchone()
        task.status = row["status"]
        task.block_reason = text(row["block_reason"])
        self.connection.commit()
        return int(row["task_id"])

    def add_source(
        self,
        task_id: int,
        source_type: str,
        path: str,
        order: int | None = None,
        width: int | None = None,
        height: int | None = None,
        check_result: str = "有效",
    ) -> int:
        suffix = Path(path).suffix.lower().lstrip(".") if not path.startswith("http") else "url"
        is_valid = int(not check_result.startswith("图片读取失败"))
        self.connection.execute(
            """
            INSERT INTO source_file(task_id, source_type, file_name, file_path, file_format,
                image_order, width, height, is_valid, check_result, created_at)
            VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(task_id, file_path) DO UPDATE SET
                source_type=excluded.source_type, image_order=excluded.image_order,
                width=excluded.width, height=excluded.height,
                is_valid=excluded.is_valid, check_result=excluded.check_result
            """,
            (
                task_id,
                source_type,
                Path(path).name if not path.startswith("http") else path.rsplit("/", 1)[-1],
                path,
                suffix,
                order,
                width,
                height,
                is_valid,
                check_result,
                now_text(),
            ),
        )
        row = self.connection.execute(
            "SELECT source_id FROM source_file WHERE task_id=? AND file_path=?", (task_id, path)
        ).fetchone()
        return int(row["source_id"])

    def add_rule(
        self,
        category: str,
        name: str,
        content: str,
        priority: int,
        metadata: dict[str, Any],
        *,
        rule_type: str = "商品图规则",
        rule_data: dict[str, Any] | None = None,
    ) -> int:
        platform = text(metadata.get("platform")) or "Mercado Libre Mexico"
        version = text(metadata.get("version")) or datetime.now().strftime("%Y-%m")
        self.connection.execute(
            """
            INSERT INTO image_rule(platform, category, rule_type, rule_name, rule_content,
                source_name, source_url, country_site, queried_at, reviewed_at,
                checked_at, next_review_month,
                query_keywords_json, query_result, change_note, rule_data_json,
                version, status, priority)
            VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(platform, category, rule_name, version) DO UPDATE SET
                rule_type=excluded.rule_type, rule_content=excluded.rule_content,
                source_name=excluded.source_name,
                source_url=excluded.source_url, country_site=excluded.country_site,
                queried_at=excluded.queried_at, reviewed_at=excluded.reviewed_at,
                checked_at=excluded.checked_at, next_review_month=excluded.next_review_month,
                query_keywords_json=excluded.query_keywords_json,
                query_result=excluded.query_result, change_note=excluded.change_note,
                rule_data_json=excluded.rule_data_json,
                status=excluded.status, priority=excluded.priority
            """,
            (
                platform,
                category,
                rule_type,
                name,
                content,
                metadata.get("source_name"),
                metadata.get("source_url"),
                metadata.get("country", "Mexico"),
                metadata.get("queried_at", metadata.get("checked_at")),
                metadata.get("reviewed_at", metadata.get("checked_at")),
                metadata.get("checked_at"),
                metadata.get("next_review_month"),
                json.dumps(metadata.get("query_keywords", []), ensure_ascii=False),
                metadata.get("query_result"),
                metadata.get("change_note"),
                json.dumps(rule_data or {}, ensure_ascii=False, sort_keys=True),
                version,
                metadata.get("status", "有效"),
                priority,
            ),
        )
        row = self.connection.execute(
            """SELECT rule_id FROM image_rule
               WHERE platform=? AND category=? AND rule_name=? AND version=?""",
            (platform, category, name, version),
        ).fetchone()
        return int(row["rule_id"])

    def stop_duplicate_active_rules(self, canonical_platform: str, version: str) -> int:
        """停用同版本、同规则名的旧平台标识副本；保留历史记录。"""
        cursor = self.connection.execute(
            """
            UPDATE image_rule AS legacy
            SET status='停止使用', change_note=COALESCE(change_note || '；', '') || '平台标识规范化，保留历史'
            WHERE legacy.status='有效' AND legacy.version=? AND legacy.platform<>?
              AND EXISTS (
                SELECT 1 FROM image_rule AS current
                WHERE current.platform=? AND current.category=legacy.category
                  AND current.rule_name=legacy.rule_name AND current.version=legacy.version
                  AND current.status='有效'
              )
            """,
            (version, canonical_platform, canonical_platform),
        )
        self.connection.commit()
        return int(cursor.rowcount)

    def stop_unlisted_active_rules(
        self, canonical_platform: str, version: str, keep_rule_ids: list[int]
    ) -> int:
        if not keep_rule_ids:
            raise ValueError("规则同步结果为空，拒绝停用现有规则")
        placeholders = ",".join("?" for _ in keep_rule_ids)
        cursor = self.connection.execute(
            f"""
            UPDATE image_rule
            SET status='停止使用', change_note=COALESCE(change_note || '；', '') || '当前规则目录已移除，保留历史'
            WHERE platform=? AND version=? AND status='有效'
              AND rule_id NOT IN ({placeholders})
            """,
            (canonical_platform, version, *keep_rule_ids),
        )
        self.connection.commit()
        return int(cursor.rowcount)

    def active_technical_standard(self, current: datetime | None = None) -> dict[str, Any]:
        rows = self.connection.execute(
            "SELECT * FROM image_rule WHERE rule_type='技术标准' AND status='有效'"
        ).fetchall()
        if len(rows) != 1:
            raise ValueError(f"当前必须且只能有一条有效技术标准，实际为{len(rows)}条")
        row = rows[0]
        if not rule_metadata_is_current(
            {"status": row["status"], "checked_at": row["checked_at"]},
            current or datetime.now().astimezone(),
        ):
            raise ValueError("当前技术标准已过期或未复核")
        return json.loads(text(row["rule_data_json"]) or "{}")

    def replace_task_rules(self, task_id: int, rule_ids: list[int]) -> None:
        self.connection.execute("DELETE FROM task_rule WHERE task_id=?", (task_id,))
        self.connection.executemany(
            "INSERT INTO task_rule(task_id, rule_id) VALUES(?, ?)",
            [(task_id, rule_id) for rule_id in rule_ids],
        )

    def replace_plan_rules(self, plan_id: int, rule_ids: list[int]) -> None:
        self.connection.execute("DELETE FROM image_plan_rule WHERE plan_id=?", (plan_id,))
        self.connection.executemany(
            "INSERT INTO image_plan_rule(plan_id, rule_id) VALUES(?, ?)",
            [(plan_id, rule_id) for rule_id in rule_ids],
        )

    def link_rule(self, task_id: int, rule_id: int) -> None:
        self.connection.execute(
            "INSERT OR IGNORE INTO task_rule(task_id, rule_id) VALUES(?, ?)", (task_id, rule_id)
        )

    def upsert_category_prompt(
        self, category: str, image_type: str, template_content: str, version: str
    ) -> int:
        timestamp = now_text()
        template_name = f"{category}-{image_type}-通用模板"
        self.connection.execute(
            """
            INSERT INTO category_prompt(category, image_type, template_name, template_content,
                version, status, created_at, updated_at)
            VALUES(?, ?, ?, ?, ?, '有效', ?, ?)
            ON CONFLICT(category, image_type, template_name, version) DO UPDATE SET
                template_content=excluded.template_content, status='有效',
                updated_at=excluded.updated_at
            """,
            (category, image_type, template_name, template_content, version, timestamp, timestamp),
        )
        self.connection.execute(
            """
            UPDATE category_prompt SET status='停止使用', updated_at=?
            WHERE category=? AND image_type=? AND template_name=?
              AND version<>? AND status='有效'
            """,
            (timestamp, category, image_type, template_name, version),
        )
        row = self.connection.execute(
            """SELECT prompt_id FROM category_prompt
               WHERE category=? AND image_type=? AND template_name=? AND version=?""",
            (category, image_type, template_name, version),
        ).fetchone()
        return int(row["prompt_id"])

    def upsert_plan(self, task_id: int, item: dict[str, Any]) -> int:
        timestamp = now_text()
        plan_columns = {
            row["name"] for row in self.connection.execute("PRAGMA table_info(image_plan)")
        }
        legacy_prompt_column = "prompt" in plan_columns
        prompt_column = ", prompt" if legacy_prompt_column else ""
        prompt_value = ", ''" if legacy_prompt_column else ""
        prompt_update = ", prompt=''" if legacy_prompt_column else ""
        self.connection.execute(
            f"""
            INSERT INTO image_plan(task_id, image_order, image_type, requirement,
                category_prompt_id{prompt_column}, evidence_json, missing_info,
                requires_text, rule_compliant, allowed,
                status, review_status, created_at, updated_at)
            VALUES(?, ?, ?, ?, ?{prompt_value}, ?, ?, ?, ?, ?, ?, '待审核', ?, ?)
            ON CONFLICT(task_id, image_order) DO UPDATE SET
                image_type=excluded.image_type, requirement=excluded.requirement,
                category_prompt_id=excluded.category_prompt_id{prompt_update},
                evidence_json=excluded.evidence_json, missing_info=excluded.missing_info,
                requires_text=excluded.requires_text,
                rule_compliant=excluded.rule_compliant,
                allowed=excluded.allowed,
                status=CASE
                    WHEN excluded.allowed=0 THEN '待确认'
                    WHEN image_plan.allowed=0 THEN '待生成'
                    WHEN image_plan.requirement<>excluded.requirement
                      OR image_plan.evidence_json<>excluded.evidence_json THEN '待生成'
                    ELSE image_plan.status END,
                review_status=CASE
                    WHEN excluded.allowed=0 THEN '待审核'
                    WHEN image_plan.allowed=0
                      OR image_plan.requirement<>excluded.requirement
                      OR image_plan.evidence_json<>excluded.evidence_json THEN '待审核'
                    ELSE image_plan.review_status END,
                updated_at=excluded.updated_at
            """,
            (
                task_id,
                item["image_order"],
                item["image_type"],
                item["requirement"],
                item.get("category_prompt_id"),
                json.dumps(item["evidence"], ensure_ascii=False),
                item.get("missing_info") or None,
                int(item.get("requires_text", False)),
                int(item.get("rule_compliant", False)),
                int(item["allowed"]),
                "待生成" if item["allowed"] else "待确认",
                timestamp,
                timestamp,
            ),
        )
        row = self.connection.execute(
            "SELECT plan_id FROM image_plan WHERE task_id=? AND image_order=?",
            (task_id, item["image_order"]),
        ).fetchone()
        return int(row["plan_id"])

    def plan_lock_reason(self, task_id: int, plan: list[dict[str, Any]]) -> str:
        for item in plan:
            row = self.connection.execute(
                """
                SELECT p.plan_id, p.image_type, p.requirement, p.evidence_json, p.allowed,
                       count(o.output_id) AS output_count
                FROM image_plan p LEFT JOIN output_image o ON o.plan_id=p.plan_id
                WHERE p.task_id=? AND p.image_order=? GROUP BY p.plan_id
                """,
                (task_id, item["image_order"]),
            ).fetchone()
            if row is None or int(row["output_count"]) == 0:
                continue
            changed = (
                row["image_type"] != item["image_type"]
                or row["requirement"] != item["requirement"]
                or row["evidence_json"] != json.dumps(item["evidence"], ensure_ascii=False)
                or int(row["allowed"]) != int(item["allowed"])
            )
            if changed:
                return (
                    f"第{item['image_order']}张计划已有历史输出，不能在同一批次覆盖其"
                    "图片类型、要求或证据；请使用新日期批次保留追溯关系"
                )
        return ""

    def link_plan_source(self, plan_id: int, source_id: int, purpose: str) -> None:
        self.connection.execute(
            "INSERT OR IGNORE INTO image_plan_source(plan_id, source_id, purpose) VALUES(?, ?, ?)",
            (plan_id, source_id, purpose),
        )

    def link_plan_rule(self, plan_id: int, rule_id: int) -> None:
        self.connection.execute(
            "INSERT OR IGNORE INTO image_plan_rule(plan_id, rule_id) VALUES(?, ?)",
            (plan_id, rule_id),
        )

    def plan_runtime_context(
        self,
        date_name: str,
        sku: str,
        image_order: int,
        current: datetime | None = None,
    ) -> dict[str, Any]:
        plan = self.connection.execute(
            """
            SELECT p.plan_id, p.image_type, p.requirement, p.requires_text,
                   p.allowed, p.category_prompt_id, t.task_id, t.sku,
                   t.product_name, t.category, t.raw_data_json,
                   cp.template_content, cp.version AS prompt_version,
                   cp.status AS prompt_status
            FROM batch b JOIN sku_task t ON t.batch_id=b.batch_id
            JOIN image_plan p ON p.task_id=t.task_id
            LEFT JOIN category_prompt cp ON cp.prompt_id=p.category_prompt_id
            WHERE b.source_date_name=? AND t.sku=? AND p.image_order=?
            """,
            (date_name, sku, image_order),
        ).fetchone()
        if plan is None or not int(plan["allowed"]):
            raise ValueError(f"找不到允许制作的逐图计划：{date_name}/{sku}/第{image_order}张")
        if not plan["category_prompt_id"] or plan["prompt_status"] != "有效":
            raise ValueError(f"第{image_order}张缺少当前有效的类目图片模板")
        rows = self.connection.execute(
            """
            SELECT r.* FROM image_plan_rule pr
            JOIN image_rule r ON r.rule_id=pr.rule_id
            WHERE pr.plan_id=? AND r.status='有效'
            ORDER BY r.priority, r.rule_id
            """,
            (plan["plan_id"],),
        ).fetchall()
        if not rows:
            raise ValueError(f"第{image_order}张没有关联当前有效规则，禁止生图")

        current = current or datetime.now().astimezone()
        logical_keys: set[tuple[str, str]] = set()
        categories: set[str] = set()
        technical: dict[str, Any] | None = None
        rules_payload: list[dict[str, Any]] = []
        quality_checks: list[dict[str, str]] = [
            {
                "key": "source_identity",
                "rule": "商品外形、结构、颜色、标签、品牌、数量和包装必须与已确认原图及资料一致。",
                "status": "待检查",
            },
            {
                "key": "factual_accuracy",
                "rule": "不得增加资料中不存在的配件、款式、功能、尺寸、容量或包含物。",
                "status": "待检查",
            },
            {
                "key": "prohibited_content",
                "rule": "不得出现价格、折扣、水印、二维码、联系方式或未经确认的功效宣传。",
                "status": "待检查",
            },
        ]
        if int(plan["requires_text"]):
            quality_checks.append(
                {
                    "key": "text_accuracy",
                    "rule": "新增说明文字必须为准确、可读的西班牙语，并与已确认资料一致。",
                    "status": "待检查",
                }
            )
        for row in rows:
            logical_key = (text(row["category"]), text(row["rule_name"]))
            if logical_key in logical_keys:
                raise ValueError(
                    f"第{image_order}张存在重复有效规则：{logical_key[0]}/{logical_key[1]}"
                )
            logical_keys.add(logical_key)
            categories.add(text(row["category"]))
            metadata = {
                "status": row["status"],
                "checked_at": row["checked_at"],
            }
            if not rule_metadata_is_current(metadata, current):
                raise ValueError(
                    f"第{image_order}张规则已过期或未复核：{row['rule_name']}"
                )
            data = json.loads(text(row["rule_data_json"]) or "{}")
            if row["rule_type"] == "技术标准":
                if technical is not None:
                    raise ValueError(f"第{image_order}张存在多个有效技术标准")
                technical = data
            check_key = text(data.get("check_key"))
            if check_key:
                quality_checks.append(
                    {"key": check_key, "rule": text(row["rule_content"]), "status": "待检查"}
                )
            rules_payload.append(
                {
                    "rule_id": int(row["rule_id"]),
                    "category": text(row["category"]),
                    "rule_type": text(row["rule_type"]),
                    "rule_name": text(row["rule_name"]),
                    "rule_content": text(row["rule_content"]),
                    "version": text(row["version"]),
                    "priority": int(row["priority"]),
                    "inject_into_prompt": bool(data.get("inject_into_prompt", True)),
                }
            )
        if "通用" not in categories or text(plan["category"]) not in categories:
            raise ValueError(
                f"第{image_order}张必须同时关联通用规则和{text(plan['category'])}类目规则"
            )
        if technical is None:
            raise ValueError(f"第{image_order}张缺少有效技术标准，禁止生图")

        source_rows = self.connection.execute(
            """
            SELECT s.source_id, s.source_type, s.file_path, ps.purpose
            FROM image_plan_source ps JOIN source_file s ON s.source_id=ps.source_id
            WHERE ps.plan_id=? AND s.is_valid=1
            ORDER BY s.source_type, s.image_order, s.source_id
            """,
            (plan["plan_id"],),
        ).fetchall()
        source_paths = [text(row["file_path"]) for row in source_rows]
        image_sources = [
            text(row["file_path"])
            for row in source_rows
            if row["source_type"] == "商品原图"
        ]
        if not image_sources:
            raise ValueError(f"第{image_order}张没有关联有效商品原图，禁止生图")

        prompt_template = text(plan["template_content"])
        if plan["image_type"] == "商品主图":
            requires_pure_white = any(
                "纯白背景" in item["rule_content"] for item in rules_payload
            )
            if requires_pure_white and (
                "暖白" in text(plan["requirement"]) or "暖白" in prompt_template
            ):
                raise ValueError("商品主图规则冲突：通用规则要求纯白背景，但计划包含暖白背景")

        hash_payload = {
            "plan_id": int(plan["plan_id"]),
            "requirement": text(plan["requirement"]),
            "requires_text": bool(plan["requires_text"]),
            "prompt_id": int(plan["category_prompt_id"]),
            "prompt_version": text(plan["prompt_version"]),
            "prompt_template": prompt_template,
            "rules": rules_payload,
        }
        rule_set_hash = hashlib.sha256(
            json.dumps(hash_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        return {
            "plan_id": int(plan["plan_id"]),
            "task_id": int(plan["task_id"]),
            "sku": text(plan["sku"]),
            "product_name": text(plan["product_name"]),
            "category": text(plan["category"]),
            "image_order": image_order,
            "image_type": text(plan["image_type"]),
            "requirement": text(plan["requirement"]),
            "raw_data": json.loads(text(plan["raw_data_json"]) or "{}"),
            "sources": source_paths,
            "image_sources": image_sources,
            "category_template": prompt_template,
            "technical": technical,
            "rules": rules_payload,
            "quality_checks": quality_checks,
            "rule_set_hash": rule_set_hash,
        }

    def record_rule_application(self, context: dict[str, Any]) -> None:
        timestamp = now_text()
        rule_ids = [item["rule_id"] for item in context["rules"]]
        self.connection.execute(
            """
            INSERT INTO image_rule_application(plan_id, rule_set_hash, rule_ids_json, applied_at)
            VALUES(?, ?, ?, ?)
            ON CONFLICT(plan_id) DO UPDATE SET
                rule_set_hash=excluded.rule_set_hash,
                rule_ids_json=excluded.rule_ids_json,
                applied_at=excluded.applied_at
            """,
            (
                context["plan_id"],
                context["rule_set_hash"],
                json.dumps(rule_ids, ensure_ascii=False),
                timestamp,
            ),
        )
        self.connection.execute(
            "UPDATE image_plan SET rule_set_hash=?, rule_checked_at=?, updated_at=? WHERE plan_id=?",
            (context["rule_set_hash"], timestamp, timestamp, context["plan_id"]),
        )
        self.connection.commit()

    def log(
        self,
        batch_id: int,
        step: str,
        result: str,
        message: str,
        task_id: int | None = None,
        source_summary: str = "",
        rule_summary: str = "",
    ) -> None:
        self.connection.execute(
            """INSERT INTO process_log(batch_id, task_id, process_step, result,
               source_summary, rule_summary, message, created_at)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                batch_id, task_id, step, result, source_summary or None,
                rule_summary or None, message, now_text(),
            ),
        )

    def finish_batch(self, batch_id: int, status: str, note: str) -> None:
        completed_at = now_text() if status in {"已完成", "部分阻塞", "失败"} else None
        self.connection.execute(
            "UPDATE batch SET status=?, completed_at=?, note=? WHERE batch_id=?",
            (status, completed_at, note, batch_id),
        )
        self.connection.commit()

    def refresh_batch_status(self, batch_id: int) -> str:
        rows = self.connection.execute(
            "SELECT status, count(*) AS amount FROM sku_task WHERE batch_id=? GROUP BY status",
            (batch_id,),
        ).fetchall()
        counts = {row["status"]: int(row["amount"]) for row in rows}
        total = sum(counts.values())
        blocked = counts.get("已阻塞", 0) + counts.get("待确认", 0)
        completed = counts.get("已完成", 0)
        if total == 0:
            status = "失败"
        elif blocked == total:
            status = "失败"
        elif completed + blocked == total:
            status = "已完成" if blocked == 0 else "部分阻塞"
        else:
            status = "处理中"
        note = "，".join(f"{name}{amount}" for name, amount in sorted(counts.items()))
        self.finish_batch(batch_id, status, f"SKU总数{total}；{note}")
        return status

    def register_output(
        self,
        date_name: str,
        sku: str,
        image_order: int,
        output_path: Path,
        width: int,
        height: int,
        file_format: str,
        file_size: int,
        check_result: str,
        version: int,
        rule_set_hash: str,
        content_checklist: dict[str, Any],
    ) -> None:
        row = self.connection.execute(
            """
            SELECT b.batch_id, t.task_id, p.plan_id, p.image_type, p.image_order
            FROM batch b
            JOIN sku_task t ON t.batch_id=b.batch_id
            JOIN image_plan p ON p.task_id=t.task_id
            WHERE b.source_date_name=? AND t.sku=? AND p.image_order=?
            """,
            (date_name, sku, image_order),
        ).fetchone()
        if row is None:
            raise ValueError(f"找不到对应生图计划：{date_name}/{sku}/第{image_order}张")
        self.connection.execute(
            """
            INSERT INTO output_image(task_id, plan_id, image_type, image_order,
                file_name, file_path, width, height,
                file_format, file_size, auto_check_result, content_check_result,
                content_check_json, review_status, version, rule_set_hash, created_at, updated_at)
            VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Codex预检完成，待用户审核', ?,
                    '待人工审核', ?, ?, ?, ?)
            ON CONFLICT(plan_id, file_path) DO UPDATE SET
                width=excluded.width, height=excluded.height, file_format=excluded.file_format,
                file_size=excluded.file_size, auto_check_result=excluded.auto_check_result,
                content_check_result=excluded.content_check_result,
                content_check_json=excluded.content_check_json,
                review_status='待人工审核', version=excluded.version,
                rule_set_hash=excluded.rule_set_hash, updated_at=excluded.updated_at
            """,
            (
                row["task_id"],
                row["plan_id"],
                row["image_type"],
                row["image_order"],
                output_path.name,
                str(output_path),
                width,
                height,
                file_format,
                file_size,
                check_result,
                json.dumps(content_checklist, ensure_ascii=False, sort_keys=True),
                version,
                rule_set_hash,
                now_text(),
                now_text(),
            ),
        )
        self.connection.execute(
            "UPDATE image_plan SET status='已生成', review_status='待人工审核', updated_at=? WHERE plan_id=?",
            (now_text(), row["plan_id"]),
        )
        remaining = self.connection.execute(
            "SELECT count(*) FROM image_plan WHERE task_id=? AND allowed=1 AND status<>'已生成'",
            (row["task_id"],),
        ).fetchone()[0]
        if remaining == 0:
            total = self.connection.execute(
                "SELECT count(*) FROM image_plan WHERE task_id=? AND allowed=1", (row["task_id"],)
            ).fetchone()[0]
            self.connection.execute(
                "UPDATE sku_task SET status='待审核', updated_at=? WHERE task_id=?",
                (now_text(), row["task_id"]),
            )
            self.connection.execute(
                "UPDATE batch SET status='处理中', note=? WHERE batch_id=?",
                (f"商品图{total}/{total}已生成并通过自动技术检查，待人工审核", row["batch_id"]),
            )
        self.refresh_batch_status(int(row["batch_id"]))
        self.connection.commit()

    def mark_generation_failed(
        self, date_name: str, sku: str, image_order: int, error: str
    ) -> None:
        row = self.connection.execute(
            """
            SELECT b.batch_id, t.task_id, p.plan_id
            FROM batch b JOIN sku_task t ON t.batch_id=b.batch_id
            JOIN image_plan p ON p.task_id=t.task_id
            WHERE b.source_date_name=? AND t.sku=? AND p.image_order=?
            """,
            (date_name, sku, image_order),
        ).fetchone()
        if row is None:
            return
        self.connection.execute(
            "UPDATE image_plan SET status='生成失败', updated_at=? WHERE plan_id=?",
            (now_text(), row["plan_id"]),
        )
        self.connection.execute(
            "UPDATE sku_task SET status='生成失败', block_reason=?, updated_at=? WHERE task_id=?",
            (error, now_text(), row["task_id"]),
        )
        self.log(int(row["batch_id"]), "生成商品图", "失败", error, int(row["task_id"]))
        self.refresh_batch_status(int(row["batch_id"]))
        self.connection.commit()

    def mark_generation_started(self, date_name: str, sku: str, image_order: int) -> None:
        row = self.connection.execute(
            """
            SELECT b.batch_id, t.task_id, p.plan_id
            FROM batch b JOIN sku_task t ON t.batch_id=b.batch_id
            JOIN image_plan p ON p.task_id=t.task_id
            WHERE b.source_date_name=? AND t.sku=? AND p.image_order=? AND p.allowed=1
            """,
            (date_name, sku, image_order),
        ).fetchone()
        if row is None:
            raise ValueError(f"找不到允许生成的计划：{date_name}/{sku}/第{image_order}张")
        self.connection.execute(
            "UPDATE image_plan SET status='生成中', updated_at=? WHERE plan_id=?",
            (now_text(), row["plan_id"]),
        )
        self.connection.execute(
            "UPDATE sku_task SET status='生成中', block_reason=NULL, updated_at=? WHERE task_id=?",
            (now_text(), row["task_id"]),
        )
        self.connection.execute(
            "UPDATE batch SET status='处理中', completed_at=NULL WHERE batch_id=?",
            (row["batch_id"],),
        )
        self.log(int(row["batch_id"]), "生成商品图", "已开始", f"开始生成第{image_order}张", int(row["task_id"]))
        self.connection.commit()

    def latest_output_review_status(
        self, date_name: str, sku: str, image_order: int
    ) -> str:
        return text(self.latest_output_info(date_name, sku, image_order).get("review_status"))

    def latest_output_info(
        self, date_name: str, sku: str, image_order: int
    ) -> dict[str, Any]:
        row = self.connection.execute(
            """
            SELECT o.review_status, o.file_path, o.version
            FROM batch b JOIN sku_task t ON t.batch_id=b.batch_id
            JOIN image_plan p ON p.task_id=t.task_id
            JOIN output_image o ON o.plan_id=p.plan_id
            WHERE b.source_date_name=? AND t.sku=? AND p.image_order=?
            ORDER BY o.version DESC, o.output_id DESC LIMIT 1
            """,
            (date_name, sku, image_order),
        ).fetchone()
        return dict(row) if row else {}

    def review_output(
        self,
        date_name: str,
        sku: str,
        image_order: int,
        result: str,
        reason: str,
        reviewer: str,
    ) -> tuple[Path, Path | None]:
        row = self.connection.execute(
            """
            SELECT b.batch_id, t.task_id, p.plan_id, o.output_id, o.file_path, o.version
            FROM batch b JOIN sku_task t ON t.batch_id=b.batch_id
            JOIN image_plan p ON p.task_id=t.task_id
            JOIN output_image o ON o.plan_id=p.plan_id
            WHERE b.source_date_name=? AND t.sku=? AND p.image_order=?
            ORDER BY o.version DESC, o.output_id DESC LIMIT 1
            """,
            (date_name, sku, image_order),
        ).fetchone()
        if row is None:
            raise ValueError(f"找不到待审核输出：{date_name}/{sku}/第{image_order}张")
        source_path = Path(row["file_path"])
        approved = result == "approved"
        review_status = "已通过" if approved else "需重做"
        content_result = "人工内容检查通过" if approved else "人工内容检查不通过"
        self.connection.execute(
            "UPDATE output_image SET review_status=?, content_check_result=?, review_reason=?, updated_at=? WHERE output_id=?",
            (review_status, content_result, reason or None, now_text(), row["output_id"]),
        )
        self.connection.execute(
            "UPDATE image_plan SET review_status=?, status=?, updated_at=? WHERE plan_id=?",
            (review_status, "已生成" if approved else "待生成", now_text(), row["plan_id"]),
        )
        self.connection.execute(
            "INSERT INTO review_event(output_id, result, reason, reviewer, created_at) VALUES(?, ?, ?, ?, ?)",
            (row["output_id"], review_status, reason or None, reviewer or None, now_text()),
        )
        final_path: Path | None = None
        if approved:
            final_dir = source_path.parent.parent / "已通过"
            final_dir.mkdir(parents=True, exist_ok=True)
            final_path = final_dir / f"{image_order:02d}.jpeg"
            if source_path.resolve() != final_path.resolve():
                pending_dir = source_path.parent
                shutil.copy2(source_path, final_path)
                self.connection.execute(
                    "UPDATE output_image SET file_name=?, file_path=?, updated_at=? WHERE output_id=?",
                    (final_path.name, str(final_path), now_text(), row["output_id"]),
                )
                source_path.unlink()
                if pending_dir.name == "待审核" and not any(pending_dir.iterdir()):
                    pending_dir.rmdir()
                source_path = final_path
        else:
            final_candidate = source_path.parent.parent / "已通过" / f"{image_order:02d}.jpeg"
            if source_path.exists():
                source_dir = source_path.parent
                history_dir = self.path.parent / "生图历史" / date_name / sku
                history_dir.mkdir(parents=True, exist_ok=True)
                rework_path = history_dir / f"{image_order:02d}_v{int(row['version'])}.jpeg"
                if rework_path.exists():
                    raise FileExistsError(f"内部生图历史文件已存在，未覆盖：{rework_path}")
                shutil.move(str(source_path), str(rework_path))
                self.connection.execute(
                    "UPDATE output_image SET file_name=?, file_path=?, updated_at=? WHERE output_id=?",
                    (rework_path.name, str(rework_path), now_text(), row["output_id"]),
                )
                if source_dir.name in {"待审核", "已通过"} and not any(source_dir.iterdir()):
                    source_dir.rmdir()
                source_path = rework_path
            elif final_candidate.exists():
                final_candidate.unlink()
        pending = self.connection.execute(
            "SELECT count(*) FROM image_plan WHERE task_id=? AND allowed=1 AND review_status<>'已通过'",
            (row["task_id"],),
        ).fetchone()[0]
        task_status = "已完成" if pending == 0 else "需重做" if not approved else "待审核"
        self.connection.execute(
            "UPDATE sku_task SET status=?, block_reason=?, updated_at=? WHERE task_id=?",
            (task_status, reason if not approved else None, now_text(), row["task_id"]),
        )
        self.log(
            int(row["batch_id"]), "人工审核", "成功" if approved else "需重做",
            reason or review_status, int(row["task_id"]),
        )
        self.refresh_batch_status(int(row["batch_id"]))
        self.connection.commit()
        return source_path, final_path

    def return_output_to_review(
        self, date_name: str, sku: str, image_order: int
    ) -> Path:
        row = self.connection.execute(
            """
            SELECT b.batch_id, t.task_id, p.plan_id, o.output_id, o.file_path, o.version
            FROM batch b JOIN sku_task t ON t.batch_id=b.batch_id
            JOIN image_plan p ON p.task_id=t.task_id
            JOIN output_image o ON o.plan_id=p.plan_id
            WHERE b.source_date_name=? AND t.sku=? AND p.image_order=?
            ORDER BY o.version DESC, o.output_id DESC LIMIT 1
            """,
            (date_name, sku, image_order),
        ).fetchone()
        if row is None:
            raise ValueError(f"找不到可退回待审核的输出：{date_name}/{sku}/第{image_order}张")
        source_path = Path(row["file_path"])
        if not source_path.is_file():
            raise FileNotFoundError(f"登记的输出文件不存在：{source_path}")
        sku_dir = source_path.parent.parent if source_path.parent.name == "已通过" else source_path.parent
        pending_dir = sku_dir / "待审核"
        pending_dir.mkdir(parents=True, exist_ok=True)
        pending_path = pending_dir / f"{image_order:02d}_v{int(row['version'])}.jpeg"
        if source_path.resolve() != pending_path.resolve():
            if pending_path.exists():
                raise FileExistsError(f"待审核目标已存在，未覆盖：{pending_path}")
            shutil.move(str(source_path), str(pending_path))
        self.connection.execute(
            """
            UPDATE output_image
            SET file_name=?, file_path=?, review_status='待人工审核',
                content_check_result='Codex预检完成，待用户审核', review_reason=NULL, updated_at=?
            WHERE output_id=?
            """,
            (pending_path.name, str(pending_path), now_text(), row["output_id"]),
        )
        self.connection.execute(
            "UPDATE image_plan SET status='已生成', review_status='待人工审核', updated_at=? WHERE plan_id=?",
            (now_text(), row["plan_id"]),
        )
        self.connection.execute(
            "UPDATE sku_task SET status='待审核', block_reason=NULL, updated_at=? WHERE task_id=?",
            (now_text(), row["task_id"]),
        )
        self.connection.execute(
            "UPDATE batch SET status='处理中', completed_at=NULL, note='图片已生成，待用户人工审核' WHERE batch_id=?",
            (row["batch_id"],),
        )
        self.log(
            int(row["batch_id"]), "人工审核", "退回待审核",
            "撤销Codex代替用户作出的通过决定，等待用户最终审核", int(row["task_id"]),
        )
        self.connection.commit()
        return pending_path


def read_product_records(data_dir: Path) -> tuple[list[ProductRecord], list[str]]:
    records: list[ProductRecord] = []
    warnings: list[str] = []
    workbooks = sorted(
        path for path in data_dir.glob("*.xlsx") if not path.name.startswith("~$")
    )
    for workbook_path in workbooks:
        # 部分电商导出文件缺少默认样式，openpyxl的只读模式会错误地只返回A列。
        # 普通模式能完整读取这些文件的表头和数据。
        workbook = load_workbook(workbook_path, read_only=False, data_only=True)
        valid_sheet_found = False
        for sheet in workbook.worksheets:
            rows = sheet.iter_rows(values_only=True)
            try:
                header_values = next(rows)
            except StopIteration:
                continue
            headers = [text(value) for value in header_values]
            if not REQUIRED_HEADERS.issubset(set(headers)):
                continue
            valid_sheet_found = True
            for row_number, row in enumerate(rows, start=2):
                values = {headers[index]: text(value) for index, value in enumerate(row) if index < len(headers)}
                sku = values.get("商品SKU", "")
                product_name = values.get("商品名称", "")
                if not sku and not product_name:
                    continue
                if not sku:
                    warnings.append(f"{workbook_path.name}/{sheet.title}/{row_number}：商品SKU为空")
                    continue
                records.append(
                    ProductRecord(sku, product_name, values, workbook_path, sheet.title, row_number)
                )
        workbook.close()
        if not valid_sheet_found:
            warnings.append(f"{workbook_path.name}：没有同时包含商品SKU和商品名称的工作表")
    return records, warnings


def deduplicate_records(records: Iterable[ProductRecord]) -> tuple[list[ProductRecord], dict[str, str]]:
    unique: dict[str, ProductRecord] = {}
    conflicts: dict[str, str] = {}
    for record in records:
        previous = unique.get(record.sku)
        if previous is None:
            unique[record.sku] = record
        elif previous.comparable() != record.comparable():
            conflicts[record.sku] = "同一批次内存在内容不一致的重复SKU记录"
    return list(unique.values()), conflicts


def load_rules(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def technical_rule_content(technical: dict[str, Any]) -> str:
    return (
        f"图片尺寸：{technical['width']}×{technical['height']} px；"
        f"比例：{technical['ratio']}；色彩模式：{technical['color_mode']}；"
        f"输出格式：{technical['format']}；单张不超过{technical['max_size_mb']} MB；"
        f"默认数量：{technical['default_count']}张；最大数量：{technical['max_count']}张。"
    )


def rule_catalog_specs(rules: dict[str, Any], category: str | None = None) -> list[dict[str, Any]]:
    general_metadata = dict(rules.get("rule_metadata", {}))
    specs: list[dict[str, Any]] = [
        {
            "category": "通用",
            "name": "通用技术标准",
            "content": technical_rule_content(rules["technical"]),
            "priority": 1,
            "metadata": general_metadata,
            "rule_type": "技术标准",
            "rule_data": dict(rules["technical"]),
        }
    ]
    for index, content in enumerate(rules.get("general_rules", []), start=1):
        data: dict[str, Any] = {}
        if index == 1:
            data = {
                "image_types": ["商品主图"],
                "constraint_key": "main_background",
                "constraint_value": "pure_white",
            }
        specs.append(
            {
                "category": "通用",
                "name": f"通用规则{index}",
                "content": content,
                "priority": 10,
                "metadata": general_metadata,
                "rule_type": "平台通用规则",
                "rule_data": data,
            }
        )
    for item in rules.get("project_internal_rules", []):
        metadata = dict(general_metadata)
        metadata["source_name"] = "用户审核通过的项目内部执行标准"
        metadata["source_url"] = ""
        metadata["change_note"] = "基于商品图人工复盘形成，经用户审核后启用"
        specs.append(
            {
                "category": "通用",
                "name": f"项目内部规则-{text(item.get('name'))}",
                "content": text(item.get("content")),
                "priority": 30,
                "metadata": metadata,
                "rule_type": "项目内部执行标准",
                "rule_data": {
                    "image_types": list(item.get("image_types", [])),
                    "check_key": text(item.get("check_key")),
                },
            }
        )
    for item in rules.get("project_process_rules", []):
        metadata = dict(general_metadata)
        metadata["source_name"] = "用户审核通过的项目流程控制标准"
        metadata["source_url"] = ""
        metadata["change_note"] = "基于商品图流程复盘形成，经用户审核后启用"
        specs.append(
            {
                "category": "通用",
                "name": f"流程控制规则-{text(item.get('name'))}",
                "content": text(item.get("content")),
                "priority": 5,
                "metadata": metadata,
                "rule_type": "流程控制规则",
                "rule_data": {
                    "stage": text(item.get("stage")),
                    "inject_into_prompt": False,
                },
            }
        )
    categories = [category] if category else list(rules.get("categories", {}))
    for category_name in categories:
        config = rules.get("categories", {}).get(category_name)
        if not config:
            continue
        metadata = dict(config.get("rule_metadata", {}))
        offset = len(rules.get("general_rules", []))
        for index, content in enumerate(config.get("rules", []), start=1):
            specs.append(
                {
                    "category": category_name,
                    "name": f"{category_name}规则{offset + index}",
                    "content": content,
                    "priority": 20,
                    "metadata": metadata,
                    "rule_type": "商品类目规则",
                    "rule_data": {},
                }
            )
    return specs


def rule_spec_applies(spec: dict[str, Any], image_type: str) -> bool:
    image_types = list(spec.get("rule_data", {}).get("image_types", []))
    return not image_types or image_type in image_types


def sync_rule_catalog(database: Database, rules: dict[str, Any]) -> dict[str, Any]:
    specs = rule_catalog_specs(rules)
    ids: list[int] = []
    prompt_ids: list[int] = []
    for spec in specs:
        ids.append(
            database.add_rule(
                spec["category"],
                spec["name"],
                spec["content"],
                spec["priority"],
                spec["metadata"],
                rule_type=spec["rule_type"],
                rule_data=spec["rule_data"],
            )
        )
    general_metadata = rules.get("rule_metadata", {})
    canonical_platform = text(general_metadata.get("platform"))
    version = text(general_metadata.get("version"))
    stopped_duplicates = database.stop_duplicate_active_rules(canonical_platform, version)
    stopped_unlisted = database.stop_unlisted_active_rules(
        canonical_platform, version, ids
    )
    for category_name, config in rules.get("categories", {}).items():
        prompt_version = text(config.get("rule_metadata", {}).get("version")) or version
        for image_type, content in config.get("prompt_templates", {}).items():
            prompt_ids.append(
                database.upsert_category_prompt(
                    category_name, image_type, content, prompt_version
                )
            )
    database.connection.commit()
    return {
        "rule_ids": ids,
        "prompt_ids": prompt_ids,
        "stopped_duplicates": stopped_duplicates,
        "stopped_unlisted": stopped_unlisted,
        "platform": canonical_platform,
        "version": version,
    }


def load_image_observations(image_root: Path) -> tuple[dict[str, dict[str, Any]], Path | None]:
    path = image_root / "Codex原图观察.json"
    if not path.is_file():
        return {}, None
    payload = json.loads(path.read_text(encoding="utf-8"))
    items = payload.get("items", {})
    if not isinstance(items, dict):
        raise ValueError(f"原图观察文件的items必须是对象：{path}")
    return items, path


def load_user_confirmations(data_dir: Path) -> tuple[dict[str, dict[str, Any]], Path | None]:
    path = data_dir / "用户确认.json"
    if not path.is_file():
        return {}, None
    payload = json.loads(path.read_text(encoding="utf-8"))
    items = payload.get("items", {})
    if not isinstance(items, dict):
        raise ValueError(f"用户确认文件的items必须是对象：{path}")
    return items, path


def apply_image_observation(record: ProductRecord, observation: dict[str, Any]) -> None:
    field_map = {
        "image_observation": "图片观察",
        "front_confirmation": "正面原图确认",
        "angle_confirmation": "多角度原图确认",
        "detail_confirmation": "细节确认",
        "actual_quantity": "实际销售数量",
        "package_form": "实际包装形式",
        "color_style": "颜色或款式",
        "usage": "商品用途",
        "usage_method": "使用方式",
        "confirmed_function": "已确认功能",
    }
    for source_name, target_name in field_map.items():
        value = text(observation.get(source_name))
        if value:
            record.values[target_name] = value
    color_variants = observation.get("other_color_variants")
    if isinstance(color_variants, list):
        normalized = [text(item) for item in color_variants if text(item)]
        if normalized:
            record.values["其他颜色单款列表"] = json.dumps(
                normalized, ensure_ascii=False
            )


def apply_user_confirmation(record: ProductRecord, confirmation: dict[str, Any]) -> None:
    field_map = {
        "user_confirmation": "人工预检",
        "actual_quantity": "实际销售数量",
        "package_form": "实际包装形式",
        "color_style": "颜色或款式",
        "usage": "商品用途",
        "usage_method": "使用方式",
        "confirmed_function": "已确认功能",
    }
    for source_name, target_name in field_map.items():
        value = text(confirmation.get(source_name))
        if value:
            record.values[target_name] = value


def rule_metadata_is_current(metadata: dict[str, Any], current: datetime | None = None) -> bool:
    checked_at = text(metadata.get("checked_at"))
    if metadata.get("status") != "有效" or not re.match(r"^\d{4}-\d{2}-\d{2}$", checked_at):
        return False
    checked = datetime.strptime(checked_at, "%Y-%m-%d")
    current = current or datetime.now()
    return (checked.year, checked.month) == (current.year, current.month)


def classify_category(record: ProductRecord, rules: dict[str, Any]) -> dict[str, Any]:
    fields = {
        "商品名称": record.product_name,
        "商品描述": record.description,
        "备注": record.remarks,
        "平台类目": " ".join(
            record.values.get(name, "") for name in ("平台类目", "类目", "类目ID", "类目 ID")
        ),
        "图片或标签观察": " ".join(
            record.values.get(name, "") for name in ("图片观察", "包装标签", "人工预检")
        ),
    }
    matches: list[tuple[str, list[str], list[str]]] = []
    for name, config in rules["categories"].items():
        evidence: list[str] = []
        conflicts: list[str] = []
        for field_name, value in fields.items():
            lowered = value.lower()
            for keyword in config.get("keywords", []):
                if keyword.lower() in lowered:
                    evidence.append(f"{field_name}包含“{keyword}”")
            for keyword in config.get("exclude_keywords", []):
                if keyword.lower() in lowered:
                    conflicts.append(f"{field_name}包含排除词“{keyword}”")
        evidence_fields = {item.split("包含", 1)[0] for item in evidence}
        has_strong_evidence = bool(evidence_fields & {"平台类目", "图片或标签观察"})
        if evidence and (len(evidence_fields) >= 2 or has_strong_evidence):
            matches.append((name, sorted(set(evidence)), sorted(set(conflicts))))
    valid = [item for item in matches if not item[2]]
    if len(valid) == 1:
        name, evidence, conflicts = valid[0]
        return {"category": name, "status": "已确认", "evidence": evidence, "conflicts": conflicts}
    if len(valid) > 1:
        return {
            "category": "类目待确认",
            "status": "待确认",
            "evidence": [detail for _, items, _ in valid for detail in items],
            "conflicts": [f"同时命中类目：{name}" for name, _, _ in valid],
        }
    return {
        "category": "类目待确认",
        "status": "待确认",
        "evidence": [detail for _, items, _ in matches for detail in items],
        "conflicts": [detail for _, _, items in matches for detail in items]
        or ["现有文字、平台类目和人工图片观察均不足以确认类目"],
    }


def list_images(image_dir: Path) -> list[Path]:
    if not image_dir.is_dir():
        return []
    return sorted(
        path for path in image_dir.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    )


def extract_confirmed_facts(record: ProductRecord) -> list[str]:
    combined = " ".join(record.values.values())
    # SKU、商品编码和条码仅用于数据库追踪，不能进入面向生图模型的
    # 可视内容事实区，否则模型可能把这些内部识别信息排进商品图。
    facts = [f"商品名称：{record.product_name}"]
    capacities = sorted(
        set(re.findall(r"(?<!\d)\d+(?:\.\d+)?\s*(?:ml|l)\b", combined, flags=re.IGNORECASE))
    )
    if capacities:
        facts.append("已确认容量：" + "、".join(capacities))
    return facts


def make_plan(task: MatchedTask, rules: dict[str, Any]) -> list[dict[str, Any]]:
    if task.status == "已阻塞":
        return []
    def confirmed_value(*names: str) -> str:
        return next((task.record.values.get(name, "") for name in names if task.record.values.get(name, "")), "")

    combined = " ".join(task.record.values.values())
    dimensions = sorted(
        set(
            re.findall(
                r"(?<!\d)\d+(?:\.\d+)?\s*(?:mm|cm|m|ml|l)\b",
                combined,
                flags=re.IGNORECASE,
            )
        )
    )
    quantity = confirmed_value("商品数量", "每单数量", "实际销售数量", "数量")
    package_info = confirmed_value("包装信息", "实际包装形式", "包装形式", "包装")
    color_style = confirmed_value("颜色或款式", "颜色", "款式")
    image_observation = confirmed_value("图片观察", "包装标签", "人工预检")
    front_confirmation = confirmed_value("正面原图确认", "主图原图", "主要角度确认")
    angle_confirmation = confirmed_value("角度确认", "多角度原图确认", "结构图确认")
    detail_confirmation = confirmed_value("细节确认", "可确认细节")
    usage = confirmed_value("商品用途", "用途")
    usage_method = confirmed_value("使用方式", "使用方法")
    function_info = confirmed_value("已确认功能", "功能", "操作方式")
    random_shipping = any(
        keyword in combined.lower() for keyword in ("随机", "al azar", "aleatorio")
    )
    other_color_variants: list[str] = []
    raw_color_variants = confirmed_value("其他颜色单款列表")
    if raw_color_variants:
        try:
            parsed_color_variants = json.loads(raw_color_variants)
        except json.JSONDecodeError:
            parsed_color_variants = []
        if isinstance(parsed_color_variants, list):
            other_color_variants = [
                text(item) for item in parsed_color_variants if text(item)
            ][:4]
    suppress_quantity_display = any(
        keyword in quantity.lower()
        for keyword in ("不表达每单销售数量", "不表达销售数量", "sin indicar cantidad")
    )
    all_sources = [str(path) for path in task.images]
    first_source = all_sources[:1]
    detail_source = all_sources[1:2] or first_source
    front_ok = bool(first_source and front_confirmation and quantity and package_info and color_style)
    main_missing = []
    if not first_source or not front_confirmation:
        main_missing.append("商品正面或主要角度原图确认")
    if not quantity:
        main_missing.append("实际销售数量")
    if not package_info:
        main_missing.append("实际包装形式")
    if not color_style:
        main_missing.append("商品颜色或款式")
    common_product_evidence = [item for item in (quantity, package_info, color_style, image_observation) if item]
    candidates = [
        {
            "image_type": "商品主图",
            "requirement": "纯白无缝背景、柔和自然侧光和真实接触阴影，正面完整展示实际销售商品；保持数量、结构和比例，不出现抠图粘贴感、硬边、光晕、悬浮、圆台、促销文字、水印或二维码。",
            "allowed": front_ok,
            "missing_info": "缺少" + "、".join(main_missing) if main_missing else "",
            "evidence": first_source + common_product_evidence + ([front_confirmation] if front_confirmation else []),
            "source_images": first_source,
            "source_purpose": "锁定商品正面身份、销售数量和包装形式",
            "product_evidence": common_product_evidence,
            "requires_text": False,
            "rule_compliant": True,
        },
        {
            "image_type": "多角度图",
            "requirement": "仅展示有真实来源的其他角度，不推测背面、侧面或隐藏结构。",
            "allowed": bool(len(all_sources) >= 2 and angle_confirmation),
            "missing_info": "缺少对应角度的真实原图、结构图或用户确认资料" if len(all_sources) < 2 or not angle_confirmation else "",
            "evidence": all_sources[:3] + ([angle_confirmation] if angle_confirmation else []),
            "source_images": all_sources[:3],
            "source_purpose": "对应角度依据",
            "product_evidence": [angle_confirmation] if angle_confirmation else [],
            "requires_text": False,
            "rule_compliant": True,
        },
        {
            "image_type": "商品细节图",
            "requirement": "使用微距特写放大原图可确认的喷头、瓶颈、扩香棒根部、玻璃、液面或标签材质；构图必须与完整主图明显不同，不得重绘标签或虚构细节。",
            "allowed": bool(detail_source and detail_confirmation),
            "missing_info": "缺少可确认的清晰商品细节" if not detail_source or not detail_confirmation else "",
            "evidence": detail_source + ([detail_confirmation] if detail_confirmation else []),
            "source_images": detail_source,
            "source_purpose": "真实细节依据",
            "product_evidence": [detail_confirmation] if detail_confirmation else [],
            "requires_text": False,
            "rule_compliant": True,
        },
        {
            "image_type": "商品尺寸图",
            "requirement": "只标注资料中已确认的尺寸或容量；容量按容积信息表达，不得借用高度线、宽度线或长度刻度造成量纲误导。使用物理尺寸前必须先判断数值对应的测量对象；扩香棒、喷头、挂绳等可拆卸或突出配件不得自动计入瓶身或主体尺寸。尺寸线必须落在资料明确对应的实体边界；资料无法确认边界时只能用文字说明，不得绘制可能误导的尺寸线。采用低对比自然材质背景、清晰留白及细字重小字号排版，禁止粗体大数字、高饱和色块、胶囊框或促销信息图。",
            "allowed": bool(first_source and dimensions),
            "missing_info": "缺少明确尺寸或容量及来源" if not dimensions else "",
            "evidence": first_source + (["已确认尺寸或容量：" + "、".join(dimensions)] if dimensions else []),
            "source_images": first_source,
            "source_purpose": "商品身份和尺寸/容量依据",
            "product_evidence": ["、".join(dimensions)] if dimensions else [],
            "requires_text": True,
            "rule_compliant": True,
        },
        {
            "image_type": "包装清单图",
            "requirement": "在符合用途的自然场景中只展示资料确认的一件实际销售商品，并用细小西语标注 CONTENIDO 和确认数量；不得使用白底大号 1PC，也不得把场景道具列入包含物。",
            "allowed": bool(first_source and quantity and package_info and not suppress_quantity_display),
            "missing_info": "用户明确要求图片不表达每单数量" if suppress_quantity_display else ("缺少每单数量、包装内容、配件数量或包装原图" if not (first_source and quantity and package_info) else ""),
            "evidence": first_source + [item for item in (quantity, package_info) if item],
            "source_images": first_source,
            "source_purpose": "包装和包含物依据",
            "product_evidence": [item for item in (quantity, package_info) if item],
            "requires_text": True,
            "rule_compliant": True,
        },
        {
            "image_type": "功能说明图",
            "requirement": "仅说明资料明确确认的功能、操作方式或实际用途，不使用特效夸大效果。",
            "allowed": bool(first_source and function_info),
            "missing_info": "缺少经过确认的功能、操作方式或官方资料" if not function_info else "",
            "evidence": first_source + ([function_info] if function_info else []),
            "source_images": first_source,
            "source_purpose": "商品身份和功能依据",
            "product_evidence": [function_info] if function_info else [],
            "requires_text": True,
            "rule_compliant": True,
        },
        {
            "image_type": "使用场景图",
            "requirement": "按已确认用途和香型布置真实自然场景；商品相对手掌、家具、毛巾或洗手台保持可信小型比例，光线、透视和接触阴影一致；禁止通用假场景、巨型商品和功效宣传，道具不表示订单包含。",
            "allowed": bool(first_source and usage and usage_method and task.category != "类目待确认"),
            "missing_info": "缺少已确认的商品用途、使用方式或准确商品主体" if not (first_source and usage and usage_method) else "",
            "evidence": first_source + [item for item in (usage, usage_method) if item] + task.category_evidence,
            "source_images": first_source,
            "source_purpose": "商品身份、用途和使用方式依据",
            "product_evidence": [item for item in (usage, usage_method) if item],
            "requires_text": False,
            "rule_compliant": True,
        },
        {
            "image_type": "颜色款式及随机发货图",
            "requirement": "准确表达随机发货；多款展示不表示一单包含全部款式，也不表示买家可指定。",
            "allowed": bool(random_shipping and first_source and color_style),
            "missing_info": "缺少随机发货规则、可见颜色范围或真实多款式原图" if not (random_shipping and first_source and color_style) else "",
            "evidence": all_sources + (["资料明确包含随机发货表述"] if random_shipping else []),
            "source_images": all_sources,
            "source_purpose": "真实款式和随机规则依据",
            "product_evidence": [item for item in (color_style, quantity) if item],
            "requires_text": True,
            "rule_compliant": True,
        },
    ]
    if task.category == "餐桌垫" and other_color_variants:
        color_orders = (2, 3, 5, 9)
        color_candidates = []
        for color_order, color_variant in zip(color_orders, other_color_variants):
            color_candidates.append(
                {
                    "image_order": color_order,
                    "image_type": "其他颜色单款展示图",
                    "requirement": (
                        f"只展示一张{color_variant}的当前SKU餐桌垫，完整呈现与原图一致的"
                        "轮廓、图案、镂空关系、边框和纹理。画面不得出现其他颜色、"
                        "颜色选择控件、随机发货文字、数量文字、餐具或其他随货暗示。"
                    ),
                    "allowed": bool(first_source and random_shipping and color_style),
                    "missing_info": (
                        "缺少当前SKU原图、随机发货依据或已核对的目标颜色"
                        if not (first_source and random_shipping and color_style)
                        else ""
                    ),
                    "evidence": first_source + [
                        f"已核对的单独展示颜色：{color_variant}",
                        color_style,
                    ],
                    "source_images": first_source,
                    "source_purpose": "锁定当前SKU造型、图案和目标颜色依据",
                    "product_evidence": [color_variant, color_style],
                    "requires_text": False,
                    "rule_compliant": True,
                }
            )
        fixed_candidates = [
            dict(candidates[0], image_order=1),
            dict(candidates[3], image_order=4),
            dict(candidates[5], image_order=6),
            dict(candidates[6], image_order=7),
            dict(candidates[7], image_order=8),
        ]
        candidates = sorted(fixed_candidates + color_candidates, key=lambda item: item["image_order"])
    plan: list[dict[str, Any]] = []
    allowed_count = 0
    max_count = int(rules["technical"]["max_count"])
    for index, candidate in enumerate(candidates, start=1):
        if candidate["allowed"]:
            allowed_count += 1
            if allowed_count > max_count:
                candidate["allowed"] = False
                candidate["missing_info"] = f"超过当前最大图片数{max_count}张"
        candidate.update(
            {
                "image_order": int(candidate.get("image_order", index)),
                "status": "待生成" if candidate["allowed"] else "待确认",
                "review_status": "待审核",
            }
        )
        plan.append(candidate)
    return plan


def prepare_codex_jobs(
    project_root: Path,
    date_name: str,
    *,
    force: bool = False,
) -> dict[str, Any]:
    """准备由当前Codex会话使用内置imagegen执行的任务，不调用OpenAI API。"""
    data_dir = project_root / "输入" / "商品资料" / date_name
    output_root = project_root / "输出" / "商品图" / date_name
    records, warnings = read_product_records(data_dir)
    records, conflicts = deduplicate_records(records)
    if warnings:
        raise ValueError("；".join(warnings))
    if conflicts:
        raise ValueError("；".join(f"{sku}：{reason}" for sku, reason in conflicts.items()))
    records_by_sku = {record.sku: record for record in records}

    report_path = project_root / "输出" / "批次报告" / f"{date_name}.json"
    if not report_path.is_file():
        raise FileNotFoundError(f"没有找到最新批次报告：{report_path}")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report_tasks = {text(item.get("sku")): item for item in report.get("tasks", [])}

    summary: dict[str, Any] = {
        "date": date_name,
        "mode": "codex_builtin_imagegen",
        "provider": "Codex内置生图",
        "api_key_required": False,
        "created_at": now_text(),
        "ready": 0,
        "blocked": [],
        "reused": 0,
        "registered": 0,
        "jobs": [],
    }
    plan_paths = sorted(output_root.glob("*/生图计划.json"))
    if not plan_paths:
        raise FileNotFoundError(f"没有找到生图计划：{output_root}")

    for plan_path in plan_paths:
        payload = json.loads(plan_path.read_text(encoding="utf-8"))
        sku = text(payload.get("sku"))
        latest_task = report_tasks.get(sku)
        if latest_task is None:
            raise ValueError(f"最新批次报告中缺少生图计划对应的SKU：{sku}")
        if latest_task.get("status") == "已阻塞" or payload.get("status") == "已阻塞":
            summary["blocked"].append(
                {"sku": sku, "reason": text(latest_task.get("block_reason")) or "SKU已阻塞"}
            )
            continue
        record = records_by_sku.get(sku)
        if record is None:
            raise ValueError(f"生图计划中的SKU不在Excel资料中：{sku}")
        category = text(payload.get("category"))

        for item in payload.get("plans", []):
            if not item.get("allowed", False):
                continue
            image_order = int(item["image_order"])
            pending_dir = plan_path.parent / "待审核"
            versions: list[tuple[int, Path]] = []
            for existing in pending_dir.glob(f"{image_order:02d}_v*.jpeg"):
                match = re.search(r"_v(\d+)\.jpeg$", existing.name, flags=re.IGNORECASE)
                if match:
                    versions.append((int(match.group(1)), existing))
            versions.sort(key=lambda item: item[0])
            database = Database(project_root / "数据库" / "product_image.db")
            try:
                latest_output = database.latest_output_info(
                    date_name, sku, image_order
                )
                latest_review_status = text(latest_output.get("review_status"))
                if latest_review_status == "已通过":
                    approved_technical = database.active_technical_standard()
                else:
                    try:
                        runtime_context = database.plan_runtime_context(
                            date_name, sku, image_order
                        )
                        database.record_rule_application(runtime_context)
                    except ValueError as exc:
                        summary["blocked"].append(
                            {"sku": sku, "order": image_order, "reason": str(exc)}
                        )
                        continue
            finally:
                database.close()
            latest_recorded_version = int(latest_output.get("version") or 0)
            if latest_review_status == "已通过":
                approved_path = Path(text(latest_output.get("file_path")))
                if not approved_path.is_file():
                    raise FileNotFoundError(
                        f"数据库记录为已通过，但最终图片不存在：{approved_path}"
                    )
                result = validate_output_image(
                    approved_path, {"technical": approved_technical}
                )
                if result["errors"]:
                    raise ValueError(
                        f"已通过图片未通过技术复核：{approved_path}；"
                        + "；".join(result["errors"])
                    )
                summary["reused"] += 1
                summary["registered"] += 1
                continue
            item_sources = [Path(path) for path in runtime_context["image_sources"]]
            if not item_sources or not all(path.is_file() for path in item_sources):
                raise FileNotFoundError(f"{sku}第{image_order}张数据库计划缺少现存有效原图")
            create_new_version = force or latest_review_status == "需重做"
            if versions and not create_new_version:
                version, output_path = versions[-1]
            else:
                latest_pending_version = versions[-1][0] if versions else 0
                version = max(latest_pending_version, latest_recorded_version) + 1
                output_path = pending_dir / f"{image_order:02d}_v{version}.jpeg"
            job = {
                "job_id": f"{date_name}:{sku}:{image_order}:v{version}",
                "sku": sku,
                "product_name": record.product_name,
                "category": category,
                "order": image_order,
                "version": version,
                "image_type": item["image_type"],
                "source_purpose": item.get("source_purpose", "已确认商品原图"),
                "sources": [str(path) for path in item_sources],
                "output": str(output_path),
                "context_required": True,
                "context_command": (
                    "python -m mexico_product_imaging job-context "
                    f"--project-root {json.dumps(str(project_root), ensure_ascii=False)} "
                    f"--date {date_name} --sku {json.dumps(sku, ensure_ascii=False)} "
                    f"--order {image_order}"
                ),
                "status": "等待Codex生图",
            }
            if output_path.exists() and not force:
                result = validate_output_image(
                    output_path, {"technical": runtime_context["technical"]}
                )
                if result["errors"]:
                    raise ValueError(
                        f"已有图片未通过校验，请删除或使用--force重新生成：{output_path}；"
                        + "；".join(result["errors"])
                    )
                job["status"] = "等待Codex内容预检与登记"
                job["existing_output"] = True
            summary["jobs"].append(job)

    summary["ready"] = len(summary["jobs"])
    manifest_dir = project_root / "输出" / "Codex生图任务"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = manifest_dir / f"{date_name}.json"
    summary["manifest"] = str(manifest_path)
    manifest_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


def get_job_context(
    project_root: Path,
    date_name: str,
    sku: str,
    image_order: int,
) -> dict[str, Any]:
    """每次生图前从数据库读取已启用规则；完整提示只在本次调用中临时返回。"""
    database = Database(project_root / "数据库" / "product_image.db")
    try:
        context = database.plan_runtime_context(date_name, sku, image_order)
        database.record_rule_application(context)
    finally:
        database.close()
    raw = context["raw_data"]
    record = ProductRecord(
        sku=context["sku"],
        product_name=context["product_name"],
        values=raw,
        workbook=Path("."),
        sheet="",
        row_number=0,
    )
    facts = "；".join(extract_confirmed_facts(record))
    rule_text = "；".join(
        f"[{item['rule_type']}/{item['rule_name']}] {item['rule_content']}"
        for item in context["rules"]
        if item.get("inject_into_prompt", True)
    )
    technical = context["technical"]
    prompt = (
        f"制作{technical['width']}×{technical['height']}像素、{technical['ratio']}、"
        f"{technical['color_mode']}、{technical['format']}的{context['image_type']}。"
        f"已确认商品信息：{facts}。本图要求：{context['requirement']}。"
        f"类目模板：{context['category_template']}。必须执行的已审核规则：{rule_text}"
    )
    return {
        "date": date_name,
        "sku": sku,
        "order": image_order,
        "image_type": context["image_type"],
        "rule_set_hash": context["rule_set_hash"],
        "rule_ids": [item["rule_id"] for item in context["rules"]],
        "sources": context["sources"],
        "image_sources": context["image_sources"],
        "prompt": prompt,
        "quality_checks": context["quality_checks"],
    }


def validate_content_checklist(
    expected: list[dict[str, str]], submitted: dict[str, Any]
) -> dict[str, str]:
    expected_keys = {item["key"] for item in expected}
    submitted_keys = set(submitted)
    if submitted_keys != expected_keys:
        missing = sorted(expected_keys - submitted_keys)
        extra = sorted(submitted_keys - expected_keys)
        details = []
        if missing:
            details.append("缺少：" + "、".join(missing))
        if extra:
            details.append("多出：" + "、".join(extra))
        raise ValueError("内容预检项目与当前规则不一致；" + "；".join(details))
    normalized = {key: text(value) for key, value in submitted.items()}
    failed = [key for key, value in normalized.items() if value != "通过"]
    if failed:
        raise ValueError("以下内容预检未通过，必须先自动重做：" + "、".join(failed))
    return normalized


def generate_images(
    project_root: Path,
    date_name: str,
    *,
    model: str = "gpt-image-2",
    quality: str = "high",
    force: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """兼容旧调用：不再调用API，只准备Codex内置生图任务。"""
    summary = prepare_codex_jobs(project_root, date_name, force=force)
    summary["legacy_options_ignored"] = {
        "model": model,
        "quality": quality,
        "dry_run": dry_run,
    }
    return summary


def sync_project_rules(project_root: Path) -> dict[str, Any]:
    rules = load_rules(project_root / "配置" / "规则.json")
    database = Database(project_root / "数据库" / "product_image.db")
    try:
        result = sync_rule_catalog(database, rules)
    finally:
        database.close()
    return result


def image_dimensions(path: Path) -> tuple[int | None, int | None, str]:
    try:
        with Image.open(path) as image:
            width, height = image.size
        return width, height, "有效"
    except Exception as exc:  # noqa: BLE001
        return None, None, f"图片读取失败：{exc}"


def validate_output_image(path: Path, rules: dict[str, Any]) -> dict[str, Any]:
    technical = rules["technical"]
    errors: list[str] = []
    with Image.open(path) as image:
        width, height = image.size
        mode = image.mode
        image_format = (image.format or path.suffix.lstrip(".")).upper()
    file_size = path.stat().st_size
    if width != technical["width"] or height != technical["height"]:
        errors.append(f"尺寸应为{technical['width']}×{technical['height']}，实际为{width}×{height}")
    if mode != technical["color_mode"]:
        errors.append(f"色彩模式应为{technical['color_mode']}，实际为{mode}")
    if image_format not in {"JPG", "JPEG"}:
        errors.append(f"格式应为JPG，实际为{image_format}")
    if file_size > int(technical["max_size_mb"] * 1024 * 1024):
        errors.append(f"文件大小超过{technical['max_size_mb']}MB")
    return {
        "width": width,
        "height": height,
        "mode": mode,
        "format": image_format,
        "file_size": file_size,
        "errors": errors,
    }


def register_output(
    project_root: Path,
    date_name: str,
    sku: str,
    image_order: int,
    path: Path,
    version: int | None = None,
    rule_set_hash: str = "",
    content_checklist: dict[str, Any] | None = None,
) -> dict[str, Any]:
    path = path.resolve()
    database = Database(project_root / "数据库" / "product_image.db")
    try:
        context = database.plan_runtime_context(date_name, sku, image_order)
        database.record_rule_application(context)
        if not rule_set_hash or rule_set_hash != context["rule_set_hash"]:
            raise ValueError("登记失败：必须提供与当前数据库规则一致的rule_set_hash")
        checked = validate_content_checklist(
            context["quality_checks"], content_checklist or {}
        )
        result = validate_output_image(path, {"technical": context["technical"]})
        if result["errors"]:
            raise ValueError("；".join(result["errors"]))
        if version is None:
            match = re.search(r"_v(\d+)\.[^.]+$", path.name, flags=re.IGNORECASE)
            version = int(match.group(1)) if match else 1
        database.register_output(
            date_name,
            sku,
            image_order,
            path,
            result["width"],
            result["height"],
            result["format"],
            result["file_size"],
            "通过",
            version,
            context["rule_set_hash"],
            checked,
        )
    finally:
        database.close()
    result["rule_set_hash"] = context["rule_set_hash"]
    result["content_checklist"] = checked
    return result


def review_output(
    project_root: Path,
    date_name: str,
    sku: str,
    image_order: int,
    result: str,
    reason: str = "",
    reviewer: str = "",
    checklist_confirmed: bool = False,
    user_confirmed: bool = False,
) -> dict[str, Any]:
    if result == "approved" and not checklist_confirmed:
        raise ValueError("批准前必须使用--checklist-confirmed确认已完成人工内容检查。")
    if result == "approved" and not user_confirmed:
        raise ValueError("批准前必须获得用户明确确认，并使用--user-confirmed记录该授权。")
    if result == "rework" and not reason.strip():
        raise ValueError("标记需重做时必须填写--reason。")
    database = Database(project_root / "数据库" / "product_image.db")
    try:
        source_path, final_path = database.review_output(
            date_name, sku, image_order, result, reason.strip(), reviewer.strip()
        )
    finally:
        database.close()
    return {
        "date": date_name,
        "sku": sku,
        "order": image_order,
        "result": "已通过" if result == "approved" else "需重做",
        "reviewed_output": str(source_path),
        "final_output": str(final_path) if final_path else None,
    }


def return_batch_to_review(project_root: Path, date_name: str) -> dict[str, Any]:
    database = Database(project_root / "数据库" / "product_image.db")
    try:
        rows = database.connection.execute(
            """
            SELECT t.sku, p.image_order
            FROM batch b JOIN sku_task t ON t.batch_id=b.batch_id
            JOIN image_plan p ON p.task_id=t.task_id
            WHERE b.source_date_name=? AND p.allowed=1 AND p.review_status='已通过'
            ORDER BY t.sku, p.image_order
            """,
            (date_name,),
        ).fetchall()
        returned = []
        for row in rows:
            pending_path = database.return_output_to_review(
                date_name, text(row["sku"]), int(row["image_order"])
            )
            returned.append(
                {"sku": text(row["sku"]), "order": int(row["image_order"]), "path": str(pending_path)}
            )
    finally:
        database.close()
    return {"date": date_name, "status": "待用户人工审核", "returned": len(returned), "outputs": returned}


def extract_image_urls(description: str) -> list[str]:
    return re.findall(r'https?://[^\s"<>]+', description)


def write_plan_files(output_dir: Path, task: MatchedTask, plan: list[dict[str, Any]]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    public_plan = [
        {key: value for key, value in item.items() if key != "category_prompt_id"}
        for item in plan
    ]
    payload = {
        "sku": task.record.sku,
        "product_name": task.record.product_name,
        "category": task.category,
        "category_evidence": task.category_evidence,
        "category_conflicts": task.category_conflicts,
        "status": task.status,
        "block_reason": task.block_reason,
        "source_workbook": str(task.record.workbook),
        "source_images": [str(path) for path in task.images],
        "plans": public_plan,
    }
    (output_dir / "生图计划.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def discover_dates(project_root: Path, requested: str | None) -> list[str]:
    data_root = project_root / "输入" / "商品资料"
    image_root = project_root / "输入" / "商品原图"
    if requested:
        if not (data_root / requested).is_dir() or not (image_root / requested).is_dir():
            raise FileNotFoundError(f"商品资料和商品原图中没有同时找到日期目录：{requested}")
        return [requested]
    data_dates = {path.name for path in data_root.iterdir() if path.is_dir()}
    image_dates = {path.name for path in image_root.iterdir() if path.is_dir()}
    common = data_dates & image_dates
    return sorted(common, key=normalize_date_name)


def run_batch(project_root: Path, date_name: str) -> dict[str, Any]:
    data_dir = project_root / "输入" / "商品资料" / date_name
    image_root = project_root / "输入" / "商品原图" / date_name
    batch_output = project_root / "输出" / "商品图" / date_name
    report_dir = project_root / "输出" / "批次报告"
    report_dir.mkdir(parents=True, exist_ok=True)
    rules = load_rules(project_root / "配置" / "规则.json")
    image_observations, image_observation_path = load_image_observations(image_root)
    user_confirmations, user_confirmation_path = load_user_confirmations(data_dir)
    database = Database(project_root / "数据库" / "product_image.db")
    batch_id = database.upsert_batch(date_name, data_dir, image_root, batch_output)
    report: dict[str, Any] = {
        "date": date_name,
        "batch_date": normalize_date_name(date_name),
        "started_at": now_text(),
        "warnings": [],
        "tasks": [],
    }
    try:
        catalog_sync = sync_rule_catalog(database, rules)
        database.log(
            batch_id,
            "同步执行规则",
            "成功",
            f"启用规则{len(catalog_sync['rule_ids'])}条，"
            f"类目模板{len(catalog_sync['prompt_ids'])}条，"
            f"停用重复旧规则{catalog_sync['stopped_duplicates']}条，"
            f"停用目录外旧规则{catalog_sync['stopped_unlisted']}条",
        )
        records, warnings = read_product_records(data_dir)
        report["warnings"].extend(warnings)
        records, conflicts = deduplicate_records(records)
        database.log(batch_id, "识别Excel商品资料", "成功", f"识别到{len(records)}个SKU")
        for record in sorted(records, key=lambda item: item.sku.casefold()):
            image_observation = image_observations.get(record.sku, {})
            if image_observation:
                apply_image_observation(record, image_observation)
            user_confirmation = user_confirmations.get(record.sku, {})
            if user_confirmation:
                apply_user_confirmation(record, user_confirmation)
            category_result = classify_category(record, rules)
            category = category_result["category"]
            sku_image_dir = image_root / record.sku
            found_images = list_images(sku_image_dir)
            image_checks = {
                image_path: image_dimensions(image_path) for image_path in found_images
            }
            images = [
                image_path
                for image_path, (_, _, check_result) in image_checks.items()
                if check_result == "有效"
            ]
            reasons: list[str] = []
            if record.sku in conflicts:
                reasons.append(conflicts[record.sku])
            if not sku_image_dir.is_dir():
                reasons.append("同日期原图目录中不存在对应SKU文件夹")
            elif not images:
                reasons.append("SKU文件夹内没有有效图片")
            if category_result["status"] != "已确认":
                reasons.append("类目待确认：" + "；".join(category_result["conflicts"]))
            general_metadata = rules.get("rule_metadata", {})
            category_metadata = rules["categories"].get(category, {}).get("rule_metadata", {})
            if category != "类目待确认" and (
                not rule_metadata_is_current(general_metadata)
                or not rule_metadata_is_current(category_metadata)
            ):
                reasons.append("平台或类目规则待复核")
            task = MatchedTask(
                record=record,
                category=category,
                image_dir=sku_image_dir if sku_image_dir.is_dir() else None,
                images=images,
                status="已阻塞" if reasons else "待生图",
                block_reason="；".join(reasons),
                category_evidence=category_result["evidence"],
                category_conflicts=category_result["conflicts"],
            )
            plan = make_plan(task, rules)
            if task.status != "已阻塞":
                main_plan = next((item for item in plan if item["image_type"] == "商品主图"), None)
                if not main_plan or not main_plan["allowed"]:
                    task.status = "已阻塞"
                    task.block_reason = "主图资料不足：" + (
                        main_plan["missing_info"] if main_plan else "未建立商品主图计划"
                    )
            task_id = database.upsert_task(batch_id, task)
            workbook_source_id = database.add_source(
                task_id,
                "Excel商品资料",
                str(record.workbook),
                check_result=f"{record.sheet}第{record.row_number}行",
            )
            observation_source_id = None
            if image_observation and image_observation_path:
                observation_source_id = database.add_source(
                    task_id,
                    "Codex原图观察",
                    str(image_observation_path),
                    check_result=f"已核对SKU：{record.sku}；仅使用现有原图可见事实",
                )
            user_confirmation_source_id = None
            if user_confirmation and user_confirmation_path:
                user_confirmation_source_id = database.add_source(
                    task_id,
                    "用户确认",
                    str(user_confirmation_path),
                    check_result=f"已记录用户对SKU {record.sku} 的明确确认",
                )
            source_ids: dict[str, int] = {}
            for order, image_path in enumerate(found_images, start=1):
                width, height, check_result = image_checks[image_path]
                source_ids[str(image_path)] = database.add_source(
                    task_id,
                    "商品原图",
                    str(image_path),
                    order=order,
                    width=width,
                    height=height,
                    check_result=check_result,
                )
            for url in extract_image_urls(record.description):
                database.add_source(task_id, "详细描述图片网址", url)
            applicable_specs = rule_catalog_specs(rules, category)
            rule_ids: list[int] = []
            for spec in applicable_specs:
                rule_id = database.add_rule(
                    spec["category"],
                    spec["name"],
                    spec["content"],
                    spec["priority"],
                    spec["metadata"],
                    rule_type=spec["rule_type"],
                    rule_data=spec["rule_data"],
                )
                rule_ids.append(rule_id)
            database.replace_task_rules(task_id, rule_ids)
            lock_reason = database.plan_lock_reason(task_id, plan)
            if lock_reason:
                task.status = "已阻塞"
                task.block_reason = lock_reason
                database.upsert_task(batch_id, task)
                plan = []
            category_templates = rules["categories"].get(category, {}).get(
                "prompt_templates", {}
            )
            category_prompt_ids = {
                image_type: database.upsert_category_prompt(
                    category,
                    image_type,
                    content,
                    text(category_metadata.get("version")) or text(general_metadata.get("version")),
                )
                for image_type, content in category_templates.items()
            }
            for item in plan:
                item["category_prompt_id"] = category_prompt_ids.get(item["image_type"])
                plan_id = database.upsert_plan(task_id, item)
                database.link_plan_source(plan_id, workbook_source_id, "商品资料依据")
                if observation_source_id:
                    database.link_plan_source(
                        plan_id, observation_source_id, "现有原图人工观察依据"
                    )
                for source_path in item.get("source_images", []):
                    source_id = source_ids.get(source_path)
                    if source_id:
                        database.link_plan_source(
                            plan_id, source_id, item.get("source_purpose", "商品原图依据")
                        )
                plan_rule_ids = [
                    rule_id
                    for rule_id, spec in zip(rule_ids, applicable_specs)
                    if rule_spec_applies(spec, item["image_type"])
                ]
                database.replace_plan_rules(plan_id, plan_rule_ids)
            if plan:
                output_dir = batch_output / record.sku
                write_plan_files(output_dir, task, plan)
            if task.status != "已阻塞":
                database.log(
                    batch_id,
                    "建立生图计划",
                    "成功",
                    f"建立{sum(item['allowed'] for item in plan)}张可制作计划；"
                    f"{sum(not item['allowed'] for item in plan)}种图片因资料不足跳过",
                    task_id,
                    source_summary=f"Excel 1份，有效原图{len(images)}张",
                    rule_summary=f"关联有效规则{len(rule_ids)}条；逐图按图片类型筛选",
                )
            else:
                database.log(batch_id, "匹配商品资料和原图", "阻塞", task.block_reason, task_id)
            report["tasks"].append(
                {
                    "sku": record.sku,
                    "product_name": record.product_name,
                    "category": category,
                    "category_evidence": category_result["evidence"],
                    "category_conflicts": category_result["conflicts"],
                    "status": task.status,
                    "block_reason": task.block_reason,
                    "source_workbook": str(record.workbook),
                    "source_image_dir": str(sku_image_dir),
                    "source_image_count": len(images),
                    "image_observation_source": (
                        str(image_observation_path) if image_observation else ""
                    ),
                    "user_confirmation_source": (
                        str(user_confirmation_path) if user_confirmation else ""
                    ),
                    "planned_image_count": sum(item["allowed"] for item in plan),
                    "skipped_image_type_count": sum(not item["allowed"] for item in plan),
                }
            )
        blocked = sum(item["status"] == "已阻塞" for item in report["tasks"])
        total = len(report["tasks"])
        status = "处理中" if total and blocked < total else "失败"
        note = f"SKU总数{total}，可处理{total - blocked}，阻塞{blocked}"
        database.finish_batch(batch_id, status, note)
        report["status"] = status
        report["summary"] = note
        report["updated_at"] = now_text()
        report_path = report_dir / f"{date_name}.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report
    except Exception as exc:
        database.log(batch_id, "批次处理", "失败", str(exc))
        database.finish_batch(batch_id, "失败", str(exc))
        raise
    finally:
        database.close()


def run(project_root: Path, requested_date: str | None = None) -> list[dict[str, Any]]:
    dates = discover_dates(project_root, requested_date)
    return [run_batch(project_root, date_name) for date_name in dates]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="墨西哥电商商品图批次处理")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="执行输入、处理、输出流程")
    run_parser.add_argument("--project-root", type=Path, required=True)
    run_parser.add_argument("--date", help="日期目录名称，例如2026-11-8；省略则处理全部共同日期")
    register_parser = subparsers.add_parser("register-output", help="校验并登记Codex生成的图片")
    register_parser.add_argument("--project-root", type=Path, required=True)
    register_parser.add_argument("--date", required=True)
    register_parser.add_argument("--sku", required=True)
    register_parser.add_argument("--order", type=int, required=True)
    register_parser.add_argument("--path", type=Path, required=True)
    register_parser.add_argument("--rule-set-hash", required=True)
    register_parser.add_argument(
        "--content-check-json",
        required=True,
        help='逐项预检JSON，例如 {"source_identity":"通过"}',
    )
    generate_parser = subparsers.add_parser(
        "generate-images", help="兼容旧命令：准备Codex内置生图任务，不再调用图片API"
    )
    generate_parser.add_argument("--project-root", type=Path, required=True)
    generate_parser.add_argument("--date", required=True)
    generate_parser.add_argument("--model", default="gpt-image-2")
    generate_parser.add_argument(
        "--quality", choices=("low", "medium", "high", "auto"), default="high"
    )
    generate_parser.add_argument("--force", action="store_true")
    generate_parser.add_argument("--dry-run", action="store_true")
    codex_parser = subparsers.add_parser(
        "prepare-codex-jobs", help="按现有生图计划准备Codex内置生图任务清单"
    )
    codex_parser.add_argument("--project-root", type=Path, required=True)
    codex_parser.add_argument("--date", required=True)
    codex_parser.add_argument("--force", action="store_true")
    context_parser = subparsers.add_parser(
        "job-context", help="生图前从数据库临时读取当前逐图规则和提示词"
    )
    context_parser.add_argument("--project-root", type=Path, required=True)
    context_parser.add_argument("--date", required=True)
    context_parser.add_argument("--sku", required=True)
    context_parser.add_argument("--order", type=int, required=True)
    sync_parser = subparsers.add_parser(
        "sync-rules", help="将已审核配置同步为数据库当前有效运行规则"
    )
    sync_parser.add_argument("--project-root", type=Path, required=True)
    review_parser = subparsers.add_parser(
        "review-output", help="记录人工内容审核结果，并将已通过图片移入最终目录"
    )
    review_parser.add_argument("--project-root", type=Path, required=True)
    review_parser.add_argument("--date", required=True)
    review_parser.add_argument("--sku", required=True)
    review_parser.add_argument("--order", type=int, required=True)
    review_parser.add_argument("--result", choices=("approved", "rework"), required=True)
    review_parser.add_argument("--reason", default="")
    review_parser.add_argument("--reviewer", default="")
    review_parser.add_argument("--checklist-confirmed", action="store_true")
    review_parser.add_argument("--user-confirmed", action="store_true")
    return_parser = subparsers.add_parser(
        "return-batch-to-review", help="将整批已通过图片退回待审核，等待用户最终审核"
    )
    return_parser.add_argument("--project-root", type=Path, required=True)
    return_parser.add_argument("--date", required=True)
    return parser


def cli_main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "run":
        reports = run(args.project_root.resolve(), args.date)
        print(json.dumps(reports, ensure_ascii=False, indent=2))
        return 0
    if args.command == "register-output":
        try:
            checklist = json.loads(args.content_check_json)
        except json.JSONDecodeError as exc:
            raise ValueError(f"--content-check-json不是有效JSON：{exc}") from exc
        if not isinstance(checklist, dict):
            raise ValueError("--content-check-json必须是JSON对象")
        result = register_output(
            args.project_root.resolve(),
            args.date,
            args.sku,
            args.order,
            args.path,
            rule_set_hash=args.rule_set_hash,
            content_checklist=checklist,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == "generate-images":
        result = generate_images(
            args.project_root.resolve(),
            args.date,
            model=args.model,
            quality=args.quality,
            force=args.force,
            dry_run=args.dry_run,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == "prepare-codex-jobs":
        result = prepare_codex_jobs(
            args.project_root.resolve(), args.date, force=args.force
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == "job-context":
        result = get_job_context(
            args.project_root.resolve(), args.date, args.sku, args.order
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == "sync-rules":
        result = sync_project_rules(args.project_root.resolve())
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == "review-output":
        result = review_output(
            args.project_root.resolve(),
            args.date,
            args.sku,
            args.order,
            args.result,
            reason=args.reason,
            reviewer=args.reviewer,
            checklist_confirmed=args.checklist_confirmed,
            user_confirmed=args.user_confirmed,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == "return-batch-to-review":
        result = return_batch_to_review(args.project_root.resolve(), args.date)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    return 2

