"""
Automated Integration Test Suite for DataFix AI.
Runs strictly against isolated temporary SQLite storage and temporary directories.
"""
import io
import os
import pandas as pd


def test_health_and_root_endpoints(client):
    """Verify backend health check and root metadata endpoints."""
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    root_data = root_resp.json()
    assert root_data["status"] == "online"

    health_resp = client.get("/api/health")
    assert health_resp.status_code == 200
    health_data = health_resp.json()
    assert health_data["status"] == "ok"
    assert health_data.get("database") == "connected"


def test_clean_baseline_csv_zero_false_positives(client, fixtures_dir):
    """Verify clean baseline CSV uploads cleanly and reports 0 issues."""
    clean_path = os.path.join(fixtures_dir, "clean_sample.csv")
    with open(clean_path, "rb") as f:
        upload_resp = client.post(
            "/api/upload",
            files={"file": ("clean_sample.csv", f.read(), "text/csv")},
        )
    assert upload_resp.status_code == 200
    dataset_id = upload_resp.json()["dataset"]["id"]

    analyze_resp = client.post(f"/api/analyze/{dataset_id}")
    assert analyze_resp.status_code == 200
    analysis = analyze_resp.json()
    assert analysis["total_issues"] == 0
    assert analysis["quality_score_before"] == 100.0

    # Clean up test dataset
    del_resp = client.delete(f"/api/datasets/{dataset_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["success"] is True


def test_excel_upload_and_profile(client, fixtures_dir):
    """Verify Excel (.xlsx) upload and column profiling."""
    clean_path = os.path.join(fixtures_dir, "clean_sample.csv")
    df = pd.read_csv(clean_path)
    excel_buf = io.BytesIO()
    with pd.ExcelWriter(excel_buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False)
    excel_buf.seek(0)

    upload_resp = client.post(
        "/api/upload",
        files={
            "file": (
                "excel_test.xlsx",
                excel_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert upload_resp.status_code == 200
    payload = upload_resp.json()
    dataset_id = payload["dataset"]["id"]
    assert payload["total_rows"] == len(df)
    assert payload["total_columns"] == len(df.columns)

    profile_resp = client.get(f"/api/profile/{dataset_id}")
    assert profile_resp.status_code == 200
    assert profile_resp.json()["total_rows"] == len(df)

    # Clean up
    assert client.delete(f"/api/datasets/{dataset_id}").status_code == 200


def test_end_to_end_detection_repair_validation_and_exports(client, fixtures_dir, isolated_env):
    """
    Full end-to-end integration test on dirty fixture:
    - CSV upload & analysis
    - Missing values & no-fabrication rule for personal/contact data
    - Exact & near duplicate detection
    - Future date & statistical anomaly detection
    - Auto-repair safety & idempotency
    - Individual accept/reject
    - Validation, Compare, Audit, Exports (CSV, Excel, PDF, Audit CSV)
    - Dataset deletion cleanup
    """
    dirty_path = os.path.join(fixtures_dir, "dirty_sample.csv")
    with open(dirty_path, "rb") as f:
        upload_resp = client.post(
            "/api/upload",
            files={"file": ("dirty_sample.csv", f.read(), "text/csv")},
        )
    assert upload_resp.status_code == 200
    dataset_id = upload_resp.json()["dataset"]["id"]

    # 1. Analyze
    analyze_resp = client.post(f"/api/analyze/{dataset_id}")
    assert analyze_resp.status_code == 200
    analysis = analyze_resp.json()
    assert analysis["total_issues"] >= 6

    issues_resp = client.get(f"/api/issues/{dataset_id}")
    assert issues_resp.status_code == 200
    issues = issues_resp.json()["issues"]

    # 2. Missing value & No-fabrication check on Email
    missing_emails = [
        i for i in issues if i["issue_type"] == "missing_value" and i["column_name"] == "Email"
    ]
    assert len(missing_emails) == 1
    assert "Cannot safely reconstruct" in missing_emails[0]["suggested_value"]

    # Attempting to accept missing Email must fail with HTTP 400
    bad_accept = client.post(f"/api/repair/{dataset_id}/accept/{missing_emails[0]['id']}")
    assert bad_accept.status_code == 400

    # 3. Duplicate detection (exact + near duplicate)
    dup_issues = [i for i in issues if i["issue_type"] == "duplicate"]
    assert len(dup_issues) >= 2
    exact_dups = [i for i in dup_issues if i["suggested_value"] == "Remove duplicate row"]
    near_dups = [i for i in dup_issues if "Needs manual review" in (i["suggested_value"] or "")]
    assert len(exact_dups) >= 1
    assert len(near_dups) >= 1

    # 4. Future date & outlier detection
    anomaly_issues = [i for i in issues if i["issue_type"] == "anomaly"]
    assert len(anomaly_issues) >= 1

    # 5. Reject one issue (missing Email) and verify original data remains untouched
    reject_resp = client.post(f"/api/repair/{dataset_id}/reject/{missing_emails[0]['id']}")
    assert reject_resp.status_code == 200
    assert reject_resp.json()["action"] == "rejected"

    # 6. Auto-repair safe issues
    auto_resp = client.post(f"/api/repair/{dataset_id}/auto")
    assert auto_resp.status_code == 200
    auto_data = auto_resp.json()
    assert auto_data["repaired_count"] >= 2  # Age imputation, City normalization, exact duplicate removal

    # 7. Auto-repair idempotency (second run must repair 0)
    auto_resp_2 = client.post(f"/api/repair/{dataset_id}/auto")
    assert auto_resp_2.status_code == 200
    assert auto_resp_2.json()["repaired_count"] == 0
    assert auto_resp_2.json()["quality_score_after"] == auto_data["quality_score_after"]

    # 8. Validation
    val_resp = client.post(f"/api/repair/{dataset_id}/validate")
    assert val_resp.status_code == 200
    val_data = val_resp.json()
    assert val_data["structure_matches"] is True
    assert val_data["validation_passed"] is True
    assert val_data["cleaned_row_count"] == val_data["original_row_count"] - len(exact_dups)

    # 9. Before & After Comparison
    cmp_resp = client.get(f"/api/compare/{dataset_id}")
    assert cmp_resp.status_code == 200
    cmp_data = cmp_resp.json()
    assert len(cmp_data["modified_records"]) >= 2
    assert len(cmp_data["category_comparison"]) == 5

    # 10. Audit History
    audit_resp = client.get(f"/api/audit/{dataset_id}")
    assert audit_resp.status_code == 200
    audit_data = audit_resp.json()
    assert audit_data["total_actions"] >= 3

    # 11. Exports (CSV, Excel, PDF, Audit CSV)
    csv_exp = client.get(f"/api/export/{dataset_id}/csv")
    assert csv_exp.status_code == 200
    assert b"CustomerID" in csv_exp.content

    xlsx_exp = client.get(f"/api/export/{dataset_id}/excel")
    assert xlsx_exp.status_code == 200
    assert len(xlsx_exp.content) > 500

    pdf_exp = client.get(f"/api/export/{dataset_id}/pdf")
    assert pdf_exp.status_code == 200
    assert pdf_exp.content.startswith(b"%PDF")

    audit_exp = client.get(f"/api/export/{dataset_id}/audit-csv")
    assert audit_exp.status_code == 200
    assert b"Decision" in audit_exp.content or b"decision" in audit_exp.content.lower()

    # 12. Dashboard Stats
    stats_resp = client.get("/api/stats")
    assert stats_resp.status_code == 200
    stats_data = stats_resp.json()
    assert stats_data["total_datasets"] >= 1

    # 13. Dataset Deletion & Cleanup Verification
    del_resp = client.delete(f"/api/datasets/{dataset_id}")
    assert del_resp.status_code == 200
    assert client.get(f"/api/datasets/{dataset_id}").status_code == 404
    assert not any(
        fname.startswith(dataset_id) for fname in os.listdir(isolated_env["uploads_dir"])
    )
    assert not any(
        fname.startswith(dataset_id) for fname in os.listdir(isolated_env["cleaned_dir"])
    )
