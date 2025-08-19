# app.py
# 比特币定投跟踪工具
# 功能：记录每次买入、自动统计持仓/成本/盈亏、可一键取当前价、可导出CSV、可可视化

import os
import datetime as dt
import pandas as pd
import requests
import streamlit as st
import matplotlib.pyplot as plt

st.set_page_config(page_title="比特币定投跟踪工具", layout="wide")

DATA_DIR = "data"
CSV_PATH = os.path.join(DATA_DIR, "transactions.csv")
os.makedirs(DATA_DIR, exist_ok=True)

COLUMNS = [
    "date",               # 交易日期 (YYYY-MM-DD)
    "cny_amount",         # 投入人民币金额
    "usd_cny_rate",       # 当时汇率: 1 USD = ? CNY
    "btc_price_usd",      # 当时 BTC 价格(USD)
    "usd_amount",         # 折算美元金额
    "btc_bought",         # 本次买入 BTC 数量
    "note",               # 备注
]

def load_data():
    if os.path.exists(CSV_PATH):
        df = pd.read_csv(CSV_PATH)
        # 兼容旧数据：补齐列
        for c in COLUMNS:
            if c not in df.columns:
                df[c] = None
        # 类型处理
        df = df[COLUMNS]
        df["date"] = pd.to_datetime(df["date"]).dt.date
        for col in ["cny_amount", "usd_cny_rate", "btc_price_usd", "usd_amount", "btc_bought"]:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df["note"] = df["note"].fillna("")
        return df
    else:
        return pd.DataFrame(columns=COLUMNS)

def save_data(df: pd.DataFrame):
    df.to_csv(CSV_PATH, index=False)

def append_transaction(date, cny_amount, usd_cny_rate, btc_price_usd, note):
    usd_amount = cny_amount / usd_cny_rate
    btc_bought = usd_amount / btc_price_usd
    new_row = {
        "date": date,
        "cny_amount": float(cny_amount),
        "usd_cny_rate": float(usd_cny_rate),
        "btc_price_usd": float(btc_price_usd),
        "usd_amount": float(usd_amount),
        "btc_bought": float(btc_bought),
        "note": note.strip(),
    }
    df = load_data()
    df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
    save_data(df)

def fetch_btc_price_usd():
    """ 从 CoinGecko 获取 BTC/USD 现价。失败则返回 None """
    url = "https://api.coingecko.com/api/v3/simple/price"
    params = {"ids": "bitcoin", "vs_currencies": "usd"}
    try:
        r = requests.get(url, params=params, timeout=10)
        r.raise_for_status()
        data = r.json()
        return float(data["bitcoin"]["usd"])
    except Exception:
        return None

def format_money(x):
    return f"{x:,.2f}"

def show_metrics(df, current_btc_price_usd, current_usd_cny):
    total_cny = df["cny_amount"].sum()
    total_usd = df["usd_amount"].sum()
    total_btc = df["btc_bought"].sum()

    avg_cost_usd = total_usd / total_btc if total_btc > 0 else 0.0
    avg_cost_cny = total_cny / total_btc if total_btc > 0 else 0.0

    current_value_usd = total_btc * current_btc_price_usd if total_btc > 0 else 0.0
    current_value_cny = current_value_usd * current_usd_cny

    pnl_usd = current_value_usd - total_usd
    pnl_cny = current_value_cny - total_cny
    roi = (pnl_usd / total_usd * 100) if total_usd > 0 else 0.0

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("累计投入（CNY）", f"¥{format_money(total_cny)}")
    c2.metric("累计投入（USD）", f"${format_money(total_usd)}")
    c3.metric("持币数量（BTC）", f"{total_btc:.8f}")
    c4.metric("平均成本（USD/BTC）", f"${format_money(avg_cost_usd)}")
    c5.metric("平均成本（CNY/BTC）", f"¥{format_money(avg_cost_cny)}")

    c6, c7, c8 = st.columns(3)
    c6.metric("当前市值（USD）", f"${format_money(current_value_usd)}")
    c7.metric("当前市值（CNY）", f"¥{format_money(current_value_cny)}")
    c8.metric("未实现盈亏（USD）", f"${format_money(pnl_usd)}", f"{roi:.2f}%")

def plot_charts(df, current_btc_price_usd):
    if df.empty:
        return
    tmp = df.sort_values("date").copy()
    tmp["cum_btc"] = tmp["btc_bought"].cumsum()
    tmp["cum_cny"] = tmp["cny_amount"].cumsum()
    tmp["cum_usd"] = tmp["usd_amount"].cumsum()
    # 用“当前价 × 历史累计持仓”计算当前时点的持仓价值（时间序列）
    tmp["portfolio_value_usd_now"] = tmp["cum_btc"] * current_btc_price_usd

    st.subheader("投入与持仓变化")
    # 1) 累计投入（USD）与按当前价估算的市值（USD）
    fig1, ax1 = plt.subplots()
    ax1.plot(tmp["date"], tmp["cum_usd"], label="累计投入（USD）")
    ax1.plot(tmp["date"], tmp["portfolio_value_usd_now"], label="持仓市值（USD，按当前价）")
    ax1.set_xlabel("日期")
    ax1.set_ylabel("USD")
    ax1.legend()
    st.pyplot(fig1)

    # 2) 持币数量随时间
    fig2, ax2 = plt.subplots()
    ax2.plot(tmp["date"], tmp["cum_btc"], label="累计 BTC")
    ax2.set_xlabel("日期")
    ax2.set_ylabel("BTC")
    ax2.legend()
    st.pyplot(fig2)

def main():
    st.title("沈工自用比特币定投跟踪工具（测试版）")
    st.caption("记录每次买入，自动统计持仓/成本/盈亏；支持一键获取当前价、导出CSV、表内编辑。")

    with st.sidebar:
        st.header("全局参数 / 取价")
        # 当前汇率用于“市值（CNY）/盈亏（CNY）”换算显示
        default_rate = 7.2
        df_existing = load_data()
        if not df_existing.empty:
            # 取最近一次记录的汇率作为默认
            default_rate = float(df_existing.iloc[-1]["usd_cny_rate"]) or 7.2

        current_usd_cny = st.number_input("当前汇率（1 USD = ? CNY）", value=float(default_rate), step=0.01)

        if st.button("一键获取当前 BTC/USD 价格"):
            price = fetch_btc_price_usd()
            if price:
                st.session_state["current_btc_price_usd"] = price
                st.success(f"已获取：${price:,.2f} / BTC")
            else:
                st.error("获取失败，请稍后再试或手动输入。")

        current_btc_price_usd = st.number_input(
            "当前 BTC 价格（USD）",
            value=float(st.session_state.get("current_btc_price_usd", 70000.0)),
            step=100.0
        )

        st.divider()
        st.markdown("**备注**：侧栏的“当前价/汇率”仅用于统计展示，不会改变历史记录。")

    # 录入表单
    st.subheader("新增一笔定投记录")
    with st.form("add_form", clear_on_submit=True):
        date = st.date_input("日期", value=dt.date.today())
        cny_amount = st.number_input("投入金额（人民币 CNY）", min_value=0.0, step=100.0)
        usd_cny_rate = st.number_input("当时汇率（1 USD = ? CNY）", value=float(current_usd_cny), step=0.01)
        btc_price_usd = st.number_input("当时 BTC 价格（USD）", min_value=0.0, step=50.0, value=float(current_btc_price_usd))
        note = st.text_input("备注（可选）", value="")
        submitted = st.form_submit_button("保存记录")
        if submitted:
            if cny_amount > 0 and usd_cny_rate > 0 and btc_price_usd > 0:
                append_transaction(date, cny_amount, usd_cny_rate, btc_price_usd, note)
                st.success("✅ 已保存！在下方列表中可以看到这笔记录。")
            else:
                st.error("请填写有效的金额、汇率与价格。")

    # 加载与展示数据
    df = load_data()

    # 汇总指标
    st.subheader("汇总指标")
    if df.empty:
        st.info("还没有记录。请先在上面添加一笔定投。")
    else:
        show_metrics(df, current_btc_price_usd, current_usd_cny)

    # 数据表（可编辑）
    st.subheader("历史记录（可编辑）")
    edited_df = st.data_editor(
        df,
        num_rows="dynamic",
        column_config={
            "date": st.column_config.DateColumn("date", format="YYYY-MM-DD"),
            "cny_amount": st.column_config.NumberColumn("cny_amount", help="投入人民币"),
            "usd_cny_rate": st.column_config.NumberColumn("usd_cny_rate", help="1 USD = ? CNY"),
            "btc_price_usd": st.column_config.NumberColumn("btc_price_usd", help="当时BTC价格"),
            "usd_amount": st.column_config.NumberColumn("usd_amount", help="自动计算", disabled=True),
            "btc_bought": st.column_config.NumberColumn("btc_bought", help="自动计算", disabled=True),
            "note": st.column_config.TextColumn("note"),
        },
        use_container_width=True
    )

    # 保存编辑后的表
    col_save, col_export, col_clear = st.columns([1,1,1])
    if col_save.button("保存表格修改"):
        # 重新计算依赖字段后保存
        tmp = edited_df.copy()
        tmp["date"] = pd.to_datetime(tmp["date"]).dt.date
        tmp["usd_amount"] = tmp["cny_amount"] / tmp["usd_cny_rate"]
        tmp["btc_bought"] = tmp["usd_amount"] / tmp["btc_price_usd"]
        save_data(tmp)
        st.success("已保存修改。")

    # 导出 CSV
    csv_bytes = edited_df.to_csv(index=False).encode("utf-8")
    col_export.download_button(
        "导出CSV",
        data=csv_bytes,
        file_name="transactions.csv",
        mime="text/csv"
    )

    # 清空数据
    if col_clear.button("⚠️ 清空所有数据"):
        save_data(pd.DataFrame(columns=COLUMNS))
        st.warning("已清空。请刷新页面。")

    # 可视化
    if not df.empty:
        plot_charts(df, current_btc_price_usd)

if __name__ == "__main__":
    main()