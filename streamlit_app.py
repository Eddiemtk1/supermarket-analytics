import json
import math
import random
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import altair as alt
import pandas as pd
import streamlit as st

from src.algorithms import ItemCoOccurrenceGraph
from src.analytics import BasketAnalytics
from src.basket_repository import BasketRepository
from src.data_cleaner import DataCleaner
from src.data_loader import DataLoader
from src.database_manager import DatabaseManager
from src.exporter import ReportExporter
from src.logger import ActivityLogger
from src.visualiser import VisualisationService


def load_config() -> Dict[str, Any]:
    base_dir = Path(__file__).resolve().parent
    config_path = base_dir / "config.json"
    with config_path.open("r", encoding="utf-8") as f:
        config = json.load(f)
    for key in ("csv_path", "db_path", "cleaned_csv_path", "export_dir", "charts_dir", "log_path"):
        if key in config and not Path(config[key]).is_absolute():
            config[key] = str(base_dir / config[key])
    return config


def inject_theme_css() -> None:
    st.markdown(
        """
        <style>
        [data-testid="stVerticalBlockBorderWrapper"] {
            background-color: #FFFFFF;
            border-radius: 12px;
        }
        .stApp {
            background-color: #FAF8F5;
            color: #1F1A17;
        }
        section[data-testid="stSidebar"] {
            background-color: #F3EFEA;
            border-right: 1px solid #E6DFD5;
        }
        section[data-testid="stSidebar"] button {
            border-radius: 999px !important;
            border: none !important;
            justify-content: flex-start !important;
            padding: 0.45rem 0.9rem !important;
            box-shadow: none !important;
            text-align: left !important;
            width: 100% !important;
        }
        section[data-testid="stSidebar"] button > div {
            display: flex !important;
            justify-content: flex-start !important;
            align-items: center !important;
            width: 100% !important;
            gap: 0.55rem !important;
        }
        section[data-testid="stSidebar"] button[kind="primary"] {
            background-color: #FCE4DC !important;
            color: #5C200C !important;
            font-weight: 600 !important;
        }
        section[data-testid="stSidebar"] button[kind="secondary"] {
            background-color: transparent !important;
            color: #4A423C !important;
            font-weight: 500 !important;
        }
        section[data-testid="stSidebar"] button[kind="secondary"]:hover {
            background-color: #EAE4DC !important;
            color: #1F1A17 !important;
        }
        .mp-brand {
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 4px 0 14px 0;
        }
        .mp-logo {
            width: 34px;
            height: 34px;
            border-radius: 9px;
            background: #5C200C;
            color: #FFFFFF;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 700;
            font-size: 16px;
        }
        .mp-title {
            font-weight: 700;
            font-size: 16px;
            line-height: 1.15;
            color: #1F1A17;
        }
        .mp-sub {
            font-size: 12px;
            color: #7A6F66;
        }
        .mp-status-card {
            background: #FFFFFF;
            border: 1px solid #E6DFD5;
            border-radius: 10px;
            padding: 10px 12px;
            margin-top: 12px;
            font-size: 12px;
        }
        .mp-pill {
            display: inline-block;
            background: #E2F6EE;
            color: #146C4B;
            padding: 2px 8px;
            border-radius: 999px;
            font-size: 11px;
            font-weight: 600;
        }
        .mp-kpi-card {
            background: #FFFFFF;
            border: 1px solid #E6DFD5;
            border-radius: 12px;
            padding: 14px 16px;
        }
        .mp-kpi-label {
            font-size: 12px;
            color: #7A6F66;
            margin-bottom: 4px;
        }
        .mp-kpi-val {
            font-size: 24px;
            font-weight: 700;
            color: #1F1A17;
            line-height: 1.2;
        }
        .mp-kpi-foot {
            font-size: 11px;
            color: #8A7F76;
            margin-top: 4px;
        }
        .mp-badge-teal {
            float: right;
            background: #E2F6EE;
            color: #146C4B;
            padding: 2px 8px;
            border-radius: 999px;
            font-size: 11px;
            font-weight: 600;
        }
        .mp-pair-row {
            background: #FAF8F5;
            border: 1px solid #EAE3DA;
            border-radius: 8px;
            padding: 8px 12px;
            margin-bottom: 8px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def parse_basket_size_bucket(label: str) -> Tuple[Optional[int], Optional[int]]:
    if label == "1–2 items":
        return 1, 2
    if label == "3–4 items":
        return 3, 4
    if label == "5–6 items":
        return 5, 6
    if label == "7+ items":
        return 7, None
    return None, None


def ingest_dataset(
    config: Dict[str, Any],
    loader: DataLoader,
    cleaner: DataCleaner,
    repo: BasketRepository,
    logger: ActivityLogger,
) -> None:
    raw_df = loader.load_csv(config["csv_path"])
    cleaned_df, summary = cleaner.clean(raw_df)
    repo.bulk_load(cleaned_df, replace_existing=True)

    cleaned_path = Path(config["cleaned_csv_path"])
    cleaned_path.parent.mkdir(parents=True, exist_ok=True)
    cleaned_df.to_csv(cleaned_path, index=False)

    logger.info(
        f"[Streamlit] Loaded {summary.raw_rows} raw rows -> "
        f"{summary.unique_basket_item_rows} unique rows."
    )
    st.session_state["last_cleaning_summary"] = summary
    st.session_state["last_synced_at"] = datetime.now().strftime("%H:%M:%S")


def render_analytics_dashboard(
    config: Dict[str, Any],
    repo: BasketRepository,
    analytics: BasketAnalytics,
    graph: ItemCoOccurrenceGraph,
    exporter: ReportExporter,
    visualiser: VisualisationService,
    logger: ActivityLogger,
    loader: DataLoader,
    cleaner: DataCleaner,
) -> None:
    # --- Header & Action Bar ---
    h_left, h_right = st.columns([2.4, 2.2])
    with h_left:
        st.markdown("## Analytics & KPIs Dashboard")
        st.caption(
            "Storewide basket performance, loyalty member activity, and co-occurrence insights for supermarket management."
        )
    with h_right:
        b1, b2, b3 = st.columns([1.15, 1.0, 1.25])
        refresh_clicked = b1.button("↻ Refresh", width="stretch")
        export_csv_clicked = b2.button("Export CSV", width="stretch")
        export_xlsx_clicked = b3.button("Export Excel", type="primary", width="stretch")

    if refresh_clicked:
        try:
            ingest_dataset(config, loader, cleaner, repo, logger)
            st.rerun()
        except Exception as exc:
            logger.error(str(exc))
            st.error(f"Dataset refresh failed: {exc}")

    # --- Global 4-Criteria Filter Bar ---
    all_items_list = ["All Store Items"] + sorted(graph.item_basket_counts.keys())
    with st.container(border=True):
        f1, f2, f3, f4 = st.columns(4)
        date_window = f1.selectbox(
            "Date Range",
            ["All Dates (2014–2015)", "2014 Only", "2015 Only"],
            index=0,
        )
        item_filter = f2.selectbox("Item Filter", all_items_list, index=0)
        size_bucket = f3.selectbox(
            "Basket Size",
            ["All Basket Sizes", "1–2 items", "3–4 items", "5–6 items", "7+ items"],
            index=0,
        )
        member_input = f4.text_input("Member Number", placeholder="Filter by ID (e.g. 3180)")

    year_val: Optional[int] = 2014 if date_window == "2014 Only" else (2015 if date_window == "2015 Only" else None)
    item_val: Optional[str] = None if item_filter == "All Store Items" else item_filter
    min_sz, max_sz = parse_basket_size_bucket(size_bucket)
    member_val: Optional[int] = None
    if member_input.strip():
        try:
            member_val = int(member_input.strip())
        except ValueError:
            st.warning("Member Number must be an integer (e.g., 3180).")

    filtered_df = repo.filter_records(
        member_id=member_val,
        item_name=item_val,
        year=year_val,
        min_basket_size=min_sz,
        max_basket_size=max_sz,
    )

    if export_csv_clicked:
        out_csv = exporter.export_csv(filtered_df, "filtered_baskets.csv")
        logger.info(f"[Streamlit] Exported {len(filtered_df)} filtered rows to {out_csv}")
        st.success(f"Exported {len(filtered_df):,} rows to `{out_csv}`")

    if export_xlsx_clicked:
        items_all = analytics.top_and_bottom_items(10)
        repeat_all = analytics.repeat_purchase_summary(10)
        out_xlsx = exporter.export_excel_report(
            {
                "Top_Items": items_all["top"],
                "Bottom_Items": items_all["bottom"],
                "Active_Members": analytics.most_active_members(10),
                "Repeat_Items": repeat_all["top_repeat_items"],
                "Monthly_Activity": analytics.monthly_activity(),
            },
            "supermarket_analytics_report.xlsx",
        )
        logger.info(f"[Streamlit] Exported Excel report to {out_xlsx}")
        st.success(f"Exported Excel report to `{out_xlsx}`")

    if filtered_df.empty:
        st.warning("No basket records match the current filters. Try relaxing one or more criteria.")
        return

    # --- Compute Real KPIs on Filtered Data ---
    baskets_df = (
        filtered_df.groupby(["transaction_id", "member_id", "transaction_date"], as_index=False)
        .agg(total_units=("quantity", "sum"), distinct_items=("item_name", "nunique"))
    )
    n_baskets = len(baskets_df)
    n_members = int(baskets_df["member_id"].nunique())
    n_items = int(filtered_df["item_name"].nunique())
    avg_units = round(float(baskets_df["total_units"].mean()), 2)
    med_units = int(baskets_df["total_units"].median())
    max_units = int(baskets_df["total_units"].max())

    member_trips = baskets_df.groupby("member_id")["transaction_id"].nunique()
    repeat_members = int((member_trips > 1).sum())
    repeat_pct = round((repeat_members / n_members) * 100, 1) if n_members else 0.0
    top_member_id = int(member_trips.idxmax())
    top_member_trips = int(member_trips.max())

    target_item = item_val if item_val else "whole milk"
    top_lift_list = graph.recommend_by_lift(target_item, k=1, min_co_baskets=config["min_co_baskets"])
    top_pair_text = f"{target_item.title()} + {top_lift_list[0]['item'].title()}" if top_lift_list else "N/A"
    top_pair_lift = f"{top_lift_list[0]['lift']:.2f}x Lift" if top_lift_list else "—"
    top_pair_sub = (
        f"{top_lift_list[0]['co_baskets']:,} shared baskets" if top_lift_list else "No pair meets min support"
    )

    # --- KPI Row ---
    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(
        f"""
        <div class="mp-kpi-card">
            <span class="mp-badge-teal">{n_items} items</span>
            <div class="mp-kpi-label">Cleaned Baskets</div>
            <div class="mp-kpi-val">{n_baskets:,}</div>
            <div class="mp-kpi-foot">Validated checkout transactions</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    k2.markdown(
        f"""
        <div class="mp-kpi-card">
            <span class="mp-badge-teal">{repeat_pct}% repeat</span>
            <div class="mp-kpi-label">Loyalty Members</div>
            <div class="mp-kpi-val">{n_members:,}</div>
            <div class="mp-kpi-foot">Top member: #{top_member_id} ({top_member_trips} baskets)</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    k3.markdown(
        f"""
        <div class="mp-kpi-card">
            <span class="mp-badge-teal">Median: {med_units}</span>
            <div class="mp-kpi-label">Avg. Basket Size</div>
            <div class="mp-kpi-val">{avg_units} units</div>
            <div class="mp-kpi-foot">Peak basket: {max_units} units</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    k4.markdown(
        f"""
        <div class="mp-kpi-card">
            <span class="mp-badge-teal">{top_pair_lift}</span>
            <div class="mp-kpi-label">Top Affinity Pair</div>
            <div class="mp-kpi-val" style="font-size:18px;padding-top:4px;">{top_pair_text}</div>
            <div class="mp-kpi-foot">{top_pair_sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.write("")

    # --- Middle Row: Baskets Over Time + Customers Also Bought ---
    mid_left, mid_right = st.columns([1.85, 1.15])

    with mid_left:
        with st.container(border=True):
            t_col1, t_col2 = st.columns([3, 1])
            with t_col1:
                st.markdown("**Baskets Over Time**")
                st.caption("Checkout volume across store dates")
            with t_col2:
                cadence = st.radio(
                    "Cadence",
                    ["Monthly", "Daily Avg"],
                    horizontal=True,
                    label_visibility="collapsed",
                )

            baskets_df["year_month"] = baskets_df["transaction_date"].str.slice(0, 7)
            if cadence == "Monthly":
                trend_df = (
                    baskets_df.groupby("year_month", as_index=False)["transaction_id"]
                    .nunique()
                    .rename(columns={"transaction_id": "baskets"})
                    .sort_values("year_month")
                )
                y_title = "Baskets"
            else:
                daily = (
                    baskets_df.groupby(["year_month", "transaction_date"], as_index=False)["transaction_id"]
                    .nunique()
                )
                trend_df = (
                    daily.groupby("year_month", as_index=False)["transaction_id"]
                    .mean()
                    .rename(columns={"transaction_id": "baskets"})
                    .sort_values("year_month")
                )
                trend_df["baskets"] = trend_df["baskets"].round(1)
                y_title = "Avg Baskets / Day"

            area_chart = (
                alt.Chart(trend_df)
                .mark_area(
                    line={"color": "#7A341A", "strokeWidth": 2.5},
                    color=alt.Gradient(
                        gradient="linear",
                        stops=[
                            alt.GradientStop(color="rgba(122, 52, 26, 0.22)", offset=0),
                            alt.GradientStop(color="rgba(122, 52, 26, 0.02)", offset=1),
                        ],
                        x1=1,
                        x2=1,
                        y1=1,
                        y2=0,
                    ),
                    point={"color": "#7A341A", "filled": True, "size": 55},
                )
                .encode(
                    x=alt.X("year_month:N", title="Month", axis=alt.Axis(labelAngle=-40)),
                    y=alt.Y("baskets:Q", title=y_title),
                    tooltip=["year_month", "baskets"],
                )
                .properties(height=275)
                .configure(background="transparent")
                .configure_view(stroke=None)
                .configure_axis(labelColor="#5E544C", titleColor="#5E544C", gridColor="#EFEAE3")
            )
            st.altair_chart(area_chart, width="stretch")

    with mid_right:
        with st.container(border=True):
            st.markdown("**Customers Also Bought**  <span class='mp-pill'>Co-occurrence</span>", unsafe_allow_html=True)
            rec_item = st.selectbox(
                "Target item for pairings",
                options=sorted(graph.item_basket_counts.keys()),
                index=sorted(graph.item_basket_counts.keys()).index(target_item)
                if target_item in graph.item_basket_counts
                else 0,
                label_visibility="collapsed",
            )
            rank_mode = st.radio(
                "Ranking",
                ["By Lift", "By Count"],
                horizontal=True,
                label_visibility="collapsed",
            )
            recs = (
                graph.recommend_by_lift(rec_item, k=4, min_co_baskets=config["min_co_baskets"])
                if rank_mode == "By Lift"
                else graph.recommend_by_count(rec_item, k=4)
            )
            item_total_baskets = graph.item_basket_counts.get(rec_item, 1)
            if recs:
                for r in recs:
                    conf_pct = round((r["co_baskets"] / item_total_baskets) * 100, 1)
                    st.markdown(
                        f"""
                        <div class="mp-pair-row">
                            <div>
                                <div style="font-weight:600;font-size:13px;">{r['item'].title()}</div>
                                <div style="font-size:11px;color:#7A6F66;">{r['co_baskets']:,} shared baskets · Lift {r['lift']}</div>
                            </div>
                            <div style="font-weight:700;color:#146C4B;font-size:13px;">{conf_pct}%</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
            else:
                st.info("No co-occurring pairs meet the minimum support threshold.")
            st.caption(f"Graph (V={graph.num_nodes}, E={graph.num_edges}) + Bounded Min-Heap")

    # --- Bottom Row: Purchased Items + Basket Size Histogram + Most Active Members ---
    bot1, bot2, bot3 = st.columns(3)

    with bot1:
        with st.container(border=True):
            p_head, p_tog = st.columns([1.4, 1])
            p_head.markdown("**Purchased Items**")
            top_or_bot = p_tog.radio("Items", ["Top", "Bottom"], horizontal=True, label_visibility="collapsed")
            item_counts = (
                filtered_df.groupby("item_name", as_index=False)["quantity"]
                .sum()
                .rename(columns={"quantity": "total_units"})
            )
            shown_items = (
                item_counts.sort_values(["total_units", "item_name"], ascending=[False, True]).head(6)
                if top_or_bot == "Top"
                else item_counts.sort_values(["total_units", "item_name"], ascending=[True, True]).head(6)
            )
            bar_items = (
                alt.Chart(shown_items)
                .mark_bar(color="#5C200C", cornerRadiusEnd=4)
                .encode(
                    x=alt.X("total_units:Q", title="Units"),
                    y=alt.Y("item_name:N", sort="-x" if top_or_bot == "Top" else "x", title=None),
                    tooltip=["item_name", "total_units"],
                )
                .properties(height=220)
                .configure(background="transparent")
                .configure_view(stroke=None)
                .configure_axis(labelColor="#5E544C", titleColor="#5E544C", gridColor="#EFEAE3")
            )
            st.altair_chart(bar_items, width="stretch")

    with bot2:
        with st.container(border=True):
            st.markdown("**Basket Size Histogram**")
            st.caption("Distribution of units per checkout basket")
            hist_chart = (
                alt.Chart(baskets_df)
                .mark_bar(color="#187E73", cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("total_units:O", title="Units per Basket"),
                    y=alt.Y("count():Q", title="Baskets"),
                    tooltip=[alt.Tooltip("total_units:O", title="Units"), alt.Tooltip("count():Q", title="Baskets")],
                )
                .properties(height=220)
                .configure(background="transparent")
                .configure_view(stroke=None)
                .configure_axis(labelColor="#5E544C", titleColor="#5E544C", gridColor="#EFEAE3")
            )
            st.altair_chart(hist_chart, width="stretch")

    with bot3:
        with st.container(border=True):
            st.markdown("**Most Active Members**")
            st.caption("Top loyalty accounts by basket count")
            mem_df = (
                baskets_df.groupby("member_id", as_index=False)
                .agg(trips=("transaction_id", "nunique"), units=("total_units", "sum"))
                .sort_values(["trips", "units"], ascending=[False, False])
                .head(6)
            )
            mem_df["member_label"] = "#" + mem_df["member_id"].astype(str)
            mem_chart = (
                alt.Chart(mem_df)
                .mark_bar(color="#0F4C75", cornerRadiusEnd=4)
                .encode(
                    x=alt.X("trips:Q", title="Trips"),
                    y=alt.Y("member_label:N", sort="-x", title=None),
                    tooltip=["member_label", "trips", "units"],
                )
                .properties(height=220)
                .configure(background="transparent")
                .configure_view(stroke=None)
                .configure_axis(labelColor="#5E544C", titleColor="#5E544C", gridColor="#EFEAE3")
            )
            st.altair_chart(mem_chart, width="stretch")

    with st.expander("Save Publication PNG Charts (outputs/charts/)"):
        if st.button("Generate 4 PNG Charts to Disk"):
            p1 = visualiser.plot_top_items(analytics.top_and_bottom_items(10)["top"])
            p2 = visualiser.plot_monthly_activity(analytics.monthly_activity())
            p3 = visualiser.plot_basket_size_distribution(analytics.basket_size_analysis()["raw_df"])
            p4 = visualiser.plot_count_vs_lift(
                rec_item,
                graph.recommend_by_count(rec_item, config["default_top_k"]),
                graph.recommend_by_lift(rec_item, config["default_top_k"], config["min_co_baskets"]),
            )
            logger.info("[Streamlit] Generated 4 PNG analytics charts.")
            st.success(f"Saved: `{p1}`, `{p2}`, `{p3}`, `{p4}`")


def render_cleaned_records(repo: BasketRepository, exporter: ReportExporter, logger: ActivityLogger) -> None:
    st.markdown("## Cleaned Records Explorer")
    st.caption("Inspect normalised, deduplicated basket-item rows stored in SQLite.")
    c1, c2, c3 = st.columns(3)
    m_in = c1.text_input("Member ID", key="cr_mem")
    i_in = c2.text_input("Item contains", key="cr_item")
    limit_in = c3.number_input("Max rows to display", min_value=50, max_value=5000, value=250, step=50)

    df = repo.filter_records(
        member_id=int(m_in.strip()) if m_in.strip().isdigit() else None,
        item_name=i_in.strip() or None,
        limit=int(limit_in),
    )
    st.write(f"Showing **{len(df):,}** rows")
    st.dataframe(df, width="stretch", hide_index=True)
    st.download_button(
        "Download Displayed CSV",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name="cleaned_records_view.csv",
        mime="text/csv",
    )


def render_crud_page(repo: BasketRepository, logger: ActivityLogger) -> None:
    st.markdown("## Manage Records (CRUD)")
    st.caption("Add, update, or delete basket records with SQLite foreign-key and date integrity checks.")
    action = st.radio(
        "Select Operation",
        ["Add Basket Item", "Update Item Quantity", "Delete Basket Item", "Delete Transaction"],
        horizontal=True,
    )
    try:
        if action == "Add Basket Item":
            with st.form("crud_add"):
                m_id = st.number_input("Member ID", min_value=1, step=1, value=1001)
                t_date = st.text_input("Date (YYYY-MM-DD)", value="2015-08-01")
                i_name = st.text_input("Item Name", value="whole milk")
                qty = st.number_input("Quantity", min_value=1, step=1, value=1)
                if st.form_submit_button("Add Item", type="primary"):
                    tx = repo.add_basket_item(int(m_id), t_date.strip(), i_name.strip(), int(qty))
                    logger.info(f"[Streamlit] Added {i_name} x{qty} to {tx}")
                    st.success(f"Added to transaction `{tx}`")
        elif action == "Update Item Quantity":
            with st.form("crud_upd"):
                tx = st.text_input("Transaction ID (e.g. 1001_2015-08-01)")
                i_name = st.text_input("Item Name")
                qty = st.number_input("New Quantity", min_value=1, step=1, value=2)
                if st.form_submit_button("Update Quantity", type="primary"):
                    ok = repo.update_item_quantity(tx.strip(), i_name.strip(), int(qty))
                    if ok:
                        logger.info(f"[Streamlit] Updated {tx} / {i_name} -> {qty}")
                        st.success("Quantity updated.")
                    else:
                        st.warning("Record not found.")
        elif action == "Delete Basket Item":
            with st.form("crud_del_item"):
                tx = st.text_input("Transaction ID")
                i_name = st.text_input("Item Name")
                if st.form_submit_button("Delete Item", type="primary"):
                    ok = repo.delete_basket_item(tx.strip(), i_name.strip())
                    if ok:
                        logger.info(f"[Streamlit] Deleted {i_name} from {tx}")
                        st.success("Item deleted.")
                    else:
                        st.warning("Record not found.")
        else:
            with st.form("crud_del_tx"):
                tx = st.text_input("Transaction ID")
                if st.form_submit_button("Delete Transaction", type="primary"):
                    ok = repo.delete_transaction(tx.strip())
                    if ok:
                        logger.info(f"[Streamlit] Deleted transaction {tx}")
                        st.success("Transaction deleted.")
                    else:
                        st.warning("Transaction not found.")
    except Exception as exc:
        logger.error(str(exc))
        st.error(f"CRUD error: {exc}")


def render_sql_runner(repo: BasketRepository, logger: ActivityLogger) -> None:
    st.markdown("## SQL Query Runner")
    st.caption("Execute read-only SELECT / WITH queries and inspect SQLite index usage.")
    plan = repo.explain_query_plan("SELECT * FROM transactions WHERE member_id = ?", (3180,))
    st.code(f"EXPLAIN QUERY PLAN (member_id=3180): {plan}", language="text")

    default_sql = (
        "SELECT i.item_name, SUM(b.quantity) AS total_units, COUNT(DISTINCT b.transaction_id) AS baskets\n"
        "FROM basket_items b\n"
        "JOIN items i ON b.item_id = i.item_id\n"
        "GROUP BY i.item_id\n"
        "ORDER BY total_units DESC\n"
        "LIMIT 10"
    )
    query = st.text_area("Read-only SQL Query", value=default_sql, height=140)
    if st.button("Run SQL Query", type="primary"):
        try:
            res_df = repo.run_select_query(query)
            logger.info("[Streamlit] Executed custom SELECT query.")
            st.dataframe(res_df, width="stretch", hide_index=True)
        except Exception as exc:
            st.error(f"Query rejected/failed: {exc}")


def build_force_network_svg(
    graph: ItemCoOccurrenceGraph,
    max_edges: int = 75,
    by_lift: bool = False,
    min_co_baskets: int = 10,
) -> Tuple[str, int, int, float]:
    """Deterministic Fruchterman-Reingold force-directed network with community coloring."""
    width, height = 820, 560
    pad = 54

    # 1. Collect top edges
    candidates = []
    for u, nbrs in graph.adj.items():
        for v, count in nbrs.items():
            if u < v:
                if by_lift:
                    if count >= min_co_baskets:
                        candidates.append((graph.compute_lift(u, v), u, v, count))
                else:
                    candidates.append((float(count), u, v, count))
    candidates.sort(key=lambda x: x[0], reverse=True)
    top_edges = candidates[:max_edges]

    if not top_edges:
        empty_svg = (
            f'<svg viewBox="0 0 {width} {height}" width="100%" style="background:#FFFFFF;border-radius:10px;">'
            f'<text x="{width/2}" y="{height/2}" text-anchor="middle" fill="#7A6F66" font-size="14">'
            f'No edges meet the current threshold.</text></svg>'
        )
        return empty_svg, 0, 0, 0.0

    sub_adj: Dict[str, Dict[str, float]] = {}
    for score, u, v, _ in top_edges:
        sub_adj.setdefault(u, {})[v] = score
        sub_adj.setdefault(v, {})[u] = score

    nodes = sorted(sub_adj.keys())
    n_nodes = len(nodes)
    n_edges = len(top_edges)
    density = round((2 * n_edges) / (n_nodes * (n_nodes - 1)), 3) if n_nodes > 1 else 0.0

    # 2. Community detection via deterministic weighted label propagation
    comm: Dict[str, int] = {node: i for i, node in enumerate(nodes)}
    for _ in range(12):
        changed = False
        for node in nodes:
            scores: Dict[int, float] = {}
            for nbr, w in sub_adj[node].items():
                scores[comm[nbr]] = scores.get(comm[nbr], 0.0) + w
            best_c = max(scores.items(), key=lambda kv: (kv[1], -kv[0]))[0]
            if best_c != comm[node]:
                comm[node] = best_c
                changed = True
        if not changed:
            break

    # Map community IDs by size to pastel palette
    comm_sizes: Dict[int, int] = {}
    for c in comm.values():
        comm_sizes[c] = comm_sizes.get(c, 0) + 1
    ordered_comms = [c for c, _ in sorted(comm_sizes.items(), key=lambda kv: -kv[1])]
    palette = ["#F4A497", "#A9DBD1", "#C6C2DF", "#FAF0B0", "#A6C8E2", "#F4CBE0", "#F7CE9E", "#CDE2A4"]
    comm_color = {c: palette[idx % len(palette)] for idx, c in enumerate(ordered_comms)}

    # 3. Deterministic Fruchterman-Reingold force-directed layout
    rng = random.Random(42)
    pos: Dict[str, List[float]] = {
        node: [rng.uniform(pad + 40, width - pad - 40), rng.uniform(pad + 40, height - pad - 40)]
        for node in nodes
    }
    area = (width - 2 * pad) * (height - 2 * pad)
    k_opt = math.sqrt(area / max(n_nodes, 1)) * 0.92
    temp = width * 0.14

    for step in range(90):
        disp = {node: [0.0, 0.0] for node in nodes}
        for i in range(n_nodes):
            u = nodes[i]
            ux, uy = pos[u]
            for j in range(i + 1, n_nodes):
                v = nodes[j]
                dx = ux - pos[v][0]
                dy = uy - pos[v][1]
                dist = math.hypot(dx, dy) or 0.01
                rep = (k_opt * k_opt) / dist
                rx = (dx / dist) * rep
                ry = (dy / dist) * rep
                disp[u][0] += rx
                disp[u][1] += ry
                disp[v][0] -= rx
                disp[v][1] -= ry

        for _, u, v, _ in top_edges:
            dx = pos[u][0] - pos[v][0]
            dy = pos[u][1] - pos[v][1]
            dist = math.hypot(dx, dy) or 0.01
            att = (dist * dist) / k_opt
            ax = (dx / dist) * att
            ay = (dy / dist) * att
            disp[u][0] -= ax
            disp[u][1] -= ay
            disp[v][0] += ax
            disp[v][1] += ay

        # Gentle center gravity to keep disconnected islands inside frame
        for node in nodes:
            disp[node][0] += (width / 2 - pos[node][0]) * 0.04
            disp[node][1] += (height / 2 - pos[node][1]) * 0.04
            dlen = math.hypot(disp[node][0], disp[node][1]) or 0.01
            step_len = min(dlen, temp)
            pos[node][0] = min(width - pad, max(pad, pos[node][0] + (disp[node][0] / dlen) * step_len))
            pos[node][1] = min(height - pad, max(pad, pos[node][1] + (disp[node][1] / dlen) * step_len))
        temp *= 0.95

    # 4. Render edges (solid within community, dashed across communities) + nodes
    edges_svg = []
    for _, u, v, _ in top_edges:
        x1, y1 = pos[u]
        x2, y2 = pos[v]
        same_comm = comm[u] == comm[v]
        dash = "" if same_comm else 'stroke-dasharray="3,3" opacity="0.55"'
        stroke = "#8C8782" if same_comm else "#B5AEA8"
        edges_svg.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{stroke}" stroke-width="1.15" {dash} />'
        )

    deg_counts = {node: len(sub_adj[node]) for node in nodes}
    max_deg = max(deg_counts.values()) or 1
    nodes_svg = []
    # Draw smaller nodes first so hub labels stay readable on top
    for node in sorted(nodes, key=lambda x: deg_counts[x]):
        x, y = pos[node]
        r = round(12 + 17 * math.sqrt(deg_counts[node] / max_deg), 1)
        fill = comm_color[comm[node]]
        label = node.title()
        fsize = 11 if r >= 20 else 10
        nodes_svg.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" '
            f'stroke="#4A4540" stroke-width="1" fill-opacity="0.92" />'
            f'<text x="{x:.1f}" y="{y + 3.5:.1f}" text-anchor="middle" font-size="{fsize}" '
            f'font-weight="500" fill="#111111" font-family="sans-serif">{label}</text>'
        )

    svg = (
        f'<svg viewBox="0 0 {width} {height}" width="100%" '
        f'style="background:#FFFFFF;border:1px solid #E2DBD2;border-radius:10px;display:block;">'
        + "".join(edges_svg)
        + "".join(nodes_svg)
        + "</svg>"
    )
    return svg, n_nodes, n_edges, density


def build_cooccurrence_svg(
    center_item: str,
    neighbors: list,
    show_lift: bool = False,
) -> str:
    width, height = 760, 350
    cx, cy = width / 2, height / 2
    n = len(neighbors)
    if n == 0:
        return (
            f'<svg viewBox="0 0 {width} {height}" width="100%" style="background:#F4F1EC;border-radius:12px;">'
            f'<text x="{cx}" y="{cy}" text-anchor="middle" fill="#7A6F66" font-size="14">'
            f'No connected items meet the current threshold.</text></svg>'
        )

    max_score = max((r["lift"] if show_lift else r["co_baskets"]) for r in neighbors) or 1
    edges_svg = []
    labels_svg = []
    nodes_svg = []

    rx_orbit = 235 if n <= 6 else 255
    ry_orbit = 115 if n <= 6 else 125

    for idx, rec in enumerate(neighbors):
        angle = -math.pi / 2 + (2 * math.pi * idx) / n
        nx = cx + rx_orbit * math.cos(angle)
        ny = cy + ry_orbit * math.sin(angle)

        val = rec["lift"] if show_lift else rec["co_baskets"]
        ratio = val / max_score
        stroke_w = round(1.8 + 3.2 * ratio, 2)
        is_strong = ratio >= 0.6
        edge_color = "#4B938A" if is_strong else "#C4BBB2"
        node_border = "#187E73" if is_strong else "#8C7E73"

        edges_svg.append(
            f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{nx:.1f}" y2="{ny:.1f}" '
            f'stroke="{edge_color}" stroke-width="{stroke_w}" stroke-linecap="round" />'
        )

        lx = cx + 0.52 * (nx - cx)
        ly = cy + 0.52 * (ny - cy)
        badge_txt = f"{rec['lift']:.2f}x" if show_lift else f"{rec['co_baskets']:,}"
        bw = max(44, len(badge_txt) * 8 + 14)
        labels_svg.append(
            f'<rect x="{lx - bw/2:.1f}" y="{ly - 11:.1f}" width="{bw}" height="22" rx="11" '
            f'fill="#FFFFFF" stroke="#E2DBD2" stroke-width="1" />'
            f'<text x="{lx:.1f}" y="{ly + 4:.1f}" text-anchor="middle" font-size="11" '
            f'font-weight="600" fill="#1F1A17" font-family="sans-serif">{badge_txt}</text>'
        )

        label = rec["item"].title()
        nw = min(190, max(115, len(label) * 7.5 + 28))
        nodes_svg.append(
            f'<rect x="{nx - nw/2:.1f}" y="{ny - 20:.1f}" width="{nw:.1f}" height="40" rx="20" '
            f'fill="#FFFFFF" stroke="{node_border}" stroke-width="2" />'
            f'<text x="{nx:.1f}" y="{ny + 4:.1f}" text-anchor="middle" font-size="12" '
            f'font-weight="600" fill="#1F1A17" font-family="sans-serif">{label}</text>'
        )

    c_label = center_item.title()
    cw = min(210, max(135, len(c_label) * 8 + 34))
    center_svg = (
        f'<rect x="{cx - cw/2:.1f}" y="{cy - 23:.1f}" width="{cw:.1f}" height="46" rx="23" '
        f'fill="#7A2E14" />'
        f'<text x="{cx:.1f}" y="{cy + 5:.1f}" text-anchor="middle" font-size="13" '
        f'font-weight="700" fill="#FFFFFF" font-family="sans-serif">{c_label}</text>'
    )

    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" '
        f'style="background:#F4F1EC;border-radius:12px;display:block;">'
        + "".join(edges_svg)
        + "".join(labels_svg)
        + "".join(nodes_svg)
        + center_svg
        + "</svg>"
    )


def render_cooccurrence_lab(
    config: Dict[str, Any], repo: BasketRepository, graph: ItemCoOccurrenceGraph
) -> None:
    st.markdown("## Co-occurrence Lab")
    st.caption(
        f"Weighted Undirected Adjacency-List Graph (V={graph.num_nodes} nodes, E={graph.num_edges} edges) + TopKHeap"
    )

    items = sorted(graph.item_basket_counts.keys())
    if "co_target_item" not in st.session_state or st.session_state["co_target_item"] not in items:
        st.session_state["co_target_item"] = "whole milk" if "whole milk" in items else items[0]

    c1, c2, c3, c4 = st.columns([1.4, 1, 1, 1])
    target = c1.selectbox(
        "Target Item",
        options=items,
        index=items.index(st.session_state["co_target_item"]),
    )
    st.session_state["co_target_item"] = target
    top_k = c2.slider("Top-K", 3, 10, int(config["default_top_k"]))
    min_co = c3.slider("Min Co-Baskets (Lift)", 1, 50, int(config["min_co_baskets"]))
    graph_mode = c4.radio("Graph Weights", ["By Count", "By Lift"], horizontal=True)

    t0 = time.perf_counter()
    cnt_recs = graph.recommend_by_count(target, k=top_k)
    lift_recs = graph.recommend_by_lift(target, k=top_k, min_co_baskets=min_co)
    query_ms = max(0.1, round((time.perf_counter() - t0) * 1000, 2))

    # --- Visual Item Co-occurrence Graph ---
    with st.container(border=True):
        gh_left, gh_mid, gh_right = st.columns([2.2, 1.8, 1])
        with gh_left:
            st.markdown("**Item Co-occurrence Network**")
        with gh_mid:
            net_view = st.radio(
                "View",
                ["Community Network", "Target Radial"],
                horizontal=True,
                label_visibility="collapsed",
            )
        with gh_right:
            st.markdown(
                f"<div style='text-align:right;'><span class='mp-pill'>Graph Query: {query_ms}ms</span></div>",
                unsafe_allow_html=True,
            )

        if net_view == "Community Network":
            max_e = st.slider("Edges Displayed in Network", 25, 140, 75, step=5)
            net_svg, sub_n, sub_e, sub_d = build_force_network_svg(
                graph,
                max_edges=max_e,
                by_lift=(graph_mode == "By Lift"),
                min_co_baskets=min_co,
            )
            st.markdown(net_svg, unsafe_allow_html=True)
            st.caption(
                f"Color: Community (Label Propagation)  |  Solid = intra-community, Dashed = cross-community  |  "
                f"N={sub_n}, E={sub_e}, Density={sub_d}"
            )
        else:
            shown_neighbors = lift_recs if graph_mode == "By Lift" else cnt_recs
            svg_html = build_cooccurrence_svg(
                target, shown_neighbors, show_lift=(graph_mode == "By Lift")
            )
            st.markdown(svg_html, unsafe_allow_html=True)

            if shown_neighbors:
                st.caption("Re-center radial graph on connected item:")
                btn_cols = st.columns(len(shown_neighbors))
                for i, rec in enumerate(shown_neighbors):
                    if btn_cols[i].button(rec["item"].title(), key=f"recenter_{i}_{rec['item']}", width="stretch"):
                        st.session_state["co_target_item"] = rec["item"]
                        st.rerun()

    r1, r2 = st.columns(2)
    with r1:
        st.markdown(f"**Top {top_k} by Raw Co-Occurrence**")
        st.dataframe(pd.DataFrame(cnt_recs), width="stretch", hide_index=True)
    with r2:
        st.markdown(f"**Top {top_k} by Lift (min_co >= {min_co})**")
        st.dataframe(pd.DataFrame(lift_recs), width="stretch", hide_index=True)

    parity = graph.top_k_pairs(5) == repo.sql_top_cooccurring_pairs(5)
    st.success(f"SQL Self-Join vs Python Graph Top-5 Parity: **{parity}**")

    with st.expander("Breadth-First Search (BFS) Multi-Hop Related Items"):
        depth = st.slider("Max BFS Depth", 1, 3, 2)
        levels = graph.bfs_related_items(target, max_depth=depth)
        for hop, nbrs in levels.items():
            st.write(f"**Hop {hop}** ({len(nbrs)} items): {', '.join(nbrs[:25])}{' ...' if len(nbrs) > 25 else ''}")


def main() -> None:
    st.set_page_config(
        page_title="MarketPulse | Basket Analytics",
        page_icon="🛒",
        layout="wide",
    )
    inject_theme_css()

    config = load_config()
    logger = ActivityLogger(config["log_path"])
    loader = DataLoader()
    cleaner = DataCleaner()
    db = DatabaseManager(config["db_path"])
    db.initialise_schema()

    try:
        repo = BasketRepository(db)
        analytics = BasketAnalytics(db)
        visualiser = VisualisationService(config["charts_dir"])
        exporter = ReportExporter(config["export_dir"])

        kpis = analytics.summary_kpis()

        with st.sidebar:
            st.markdown(
                """
                <div class="mp-brand">
                    <div class="mp-logo">M</div>
                    <div>
                        <div class="mp-title">MarketPulse</div>
                        <div class="mp-sub">Basket Analytics</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if "active_nav" not in st.session_state:
                st.session_state["active_nav"] = "Analytics & KPIs"

            records_k = f"{kpis['unique_basket_item_rows'] / 1000:.1f}k"
            nav_items = [
                ("Analytics & KPIs", "Analytics & KPIs", ":material/bar_chart:"),
                ("Cleaned Records", f"Cleaned Records  ({records_k})", ":material/table_rows:"),
                ("Manage Records (CRUD)", "Manage Records (CRUD)", ":material/edit_note:"),
                ("SQL Query Runner", "SQL Query Runner", ":material/terminal:"),
                ("Co-occurrence Lab", "Co-occurrence Lab", ":material/hub:"),
            ]
            for key_name, label, icon_name in nav_items:
                is_active = st.session_state["active_nav"] == key_name
                if st.button(
                    label,
                    key=f"nav_{key_name}",
                    icon=icon_name,
                    type="primary" if is_active else "secondary",
                    width="stretch",
                ):
                    st.session_state["active_nav"] = key_name
                    st.rerun()

            nav = st.session_state["active_nav"]

            st.markdown("<div style='height: 10vh; min-height: 12px;'></div>", unsafe_allow_html=True)

            status_badge = "Cleaned" if kpis["unique_baskets"] > 0 else "Empty DB"
            synced = st.session_state.get("last_synced_at", "Ready")
            st.markdown(
                f"""
                <div class="mp-status-card">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <span style="color:#7A6F66;">Active Dataset</span>
                        <span class="mp-pill">{status_badge}</span>
                    </div>
                    <div style="font-weight:700;margin-top:4px;">{Path(config['csv_path']).name}</div>
                    <div style="color:#8A7F76;margin-top:2px;">{kpis['unique_baskets']:,} baskets · {synced}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        if kpis["unique_baskets"] == 0:
            st.info("Database is empty. Click below to ingest and clean the supermarket dataset.")
            if st.button("Load & Clean Dataset", type="primary"):
                ingest_dataset(config, loader, cleaner, repo, logger)
                st.rerun()
            return

        graph = ItemCoOccurrenceGraph()
        graph.build_from_baskets(repo.get_all_baskets())

        if nav == "Analytics & KPIs":
            render_analytics_dashboard(
                config, repo, analytics, graph, exporter, visualiser, logger, loader, cleaner
            )
        elif nav == "Cleaned Records":
            render_cleaned_records(repo, exporter, logger)
        elif nav == "Manage Records (CRUD)":
            render_crud_page(repo, logger)
        elif nav == "SQL Query Runner":
            render_sql_runner(repo, logger)
        else:
            render_cooccurrence_lab(config, repo, graph)
    finally:
        db.close()


if __name__ == "__main__":
    main()
