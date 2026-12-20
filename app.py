import os
import re
import json
import pandas as pd
import streamlit as st
import f  # 直接沿用你原本的 f.py

# 自動嘗試載入本機同資料夾下的 .env（若有）
f.load_local_env()

st.set_page_config(
    page_title="YouTube 留言區 AI 語意淨化器（進階版）",
    layout="wide"
)

# 超過此字數的留言會在表格中自動摺疊，並出現在下方展開區
TRUNCATE_LIMIT = 40

# ---------------- 快取函式（避免重複打 API 或爬蟲） ----------------
@st.cache_data(ttl=3600, show_spinner=False)
def cached_wiki_keywords() -> list:
    return f.fetch_external_bad_words()


@st.cache_data(ttl=600, show_spinner=False)
def cached_youtube_comments(api_key: str, video_id: str) -> list:
    return f.fetch_all_comments_native(api_key, video_id)


def load_api_key(key_name: str) -> str:
    """優先讀取 Streamlit Cloud Secrets，找不到則改讀環境變數 / .env，避免本機報錯"""
    try:
        val = st.secrets.get(key_name, "")
        if val:
            return str(val)
    except Exception:
        pass
    return os.environ.get(key_name, "")


def format_comment_preview(text: str, limit: int = TRUNCATE_LIMIT) -> str:
    """將過長或含換行的留言壓縮成單行預覽文字，超過長度自動摺疊"""
    single_line = " ".join(str(text).splitlines()).strip()
    if len(single_line) > limit:
        return single_line[:limit] + "…（過長已摺疊）"
    return single_line


def analyze_in_batches(api_key: str, comments: list, target_keywords: list, batch_size: int = 100):
    """將留言分批送給 Gemini 進行語意審查，突破單次 120 則上限"""
    all_malicious = []
    all_clean = []
    summaries = []

    chunks = [comments[i:i + batch_size] for i in range(0, len(comments), batch_size)]
    progress = st.progress(0, text="準備進行 AI 分批語意審查...")

    for idx, chunk in enumerate(chunks):
        progress.progress(
            idx / max(len(chunks), 1),
            text=f"正在分析第 {idx + 1} / {len(chunks)} 批留言（共 {len(chunk)} 則）..."
        )
        mal, clean, summary = f.analyze_and_filter_with_ai_single_call(
            api_key, chunk, target_keywords
        )
        all_malicious.extend(mal)
        all_clean.extend(clean)
        if summary and not summary.startswith("[提示]"):
            summaries.append(summary)

    progress.progress(1.0, text="全片 AI 審查完成！")
    final_summary = (
        summaries[0] if len(summaries) == 1
        else "\n\n".join(f"**第 {i + 1} 批摘要：**\n{s}" for i, s in enumerate(summaries))
        if summaries else "無法生成 AI 輿情摘要（可能逾時或配額已滿）。"
    )
    return all_malicious, all_clean, final_summary


# ---------------- 介面設計 ----------------
st.title("YouTube 留言區 AI 語意淨化器 & BlockTube 名單生成器")
st.caption("進階互動版｜支援全樓中樓分批 AI 審查、人工覆核勾選、長留言摺疊展開、圖表分析與雙格式匯出")

# 側邊欄：API 金鑰與參數
with st.sidebar:
    st.header("系統設定")
    default_yt = load_api_key("YOUTUBE_API_KEY")
    default_gm = load_api_key("GEMINI_API_KEY")

    yt_key = st.text_input("YouTube Data API Key", value=default_yt, type="password")
    gemini_key = st.text_input("Gemini API Key（選填）", value=default_gm, type="password")
    use_crawler = st.checkbox("啟用維基百科防詐詞庫（Beautiful Soup）", value=True)
    batch_size = st.slider("每批送交 AI 審查的留言數", min_value=50, max_value=120, value=100, step=10)
    st.divider()
    st.caption("提示：部署到 Streamlit Cloud 時，可將金鑰設於 Secrets，無須在公開介面輸入。")

# 主畫面：輸入區
col_url, col_kw = st.columns([1.2, 1])
with col_url:
    video_url = st.text_input("YouTube 影片連結", placeholder="https://youtu.be/...")
with col_kw:
    kw_input = st.text_input(
        "屏蔽關鍵詞（支援逗號、頓號分隔）",
        placeholder="例如：加賴, 加 Line, 詐騙, 轉帳, 匯款, 交友, 交友軟體, 交友平台, 交友網站, 交友app, 交友app推薦, 交友app下載, 交友app排行, 交友app評價"
    )

run_btn = st.button("開始全片分析與淨化", type="primary", width="stretch")

# ---------------- 執行分析 ----------------
if run_btn:
    if not yt_key:
        st.error("請先在左側輸入 YouTube Data API Key。")
        st.stop()
    try:
        video_id = f.extract_video_id(video_url)
    except ValueError as e:
        st.error(str(e))
        st.stop()

    custom_keywords = [k.strip() for k in re.split(r"[,，、;；\"'/／]+", kw_input) if k.strip()]
    scraped_keywords = []
    if use_crawler:
        with st.spinner("正在透過 Beautiful Soup 爬取維基百科防詐詞庫..."):
            scraped_keywords = cached_wiki_keywords()

    all_keywords = list(set(custom_keywords + scraped_keywords))
    if not all_keywords:
        st.warning("請至少輸入一個屏蔽關鍵詞，或勾選啟用防詐詞庫。")
        st.stop()

    with st.spinner("正在讀取全部公開留言與完整樓中樓回覆..."):
        try:
            comments = cached_youtube_comments(yt_key, video_id)
        except Exception as e:
            st.error(f"讀取 YouTube 留言失敗，請檢查 API Key 或確認影片是否開放留言：{e}")
            st.stop()

    if not comments:
        st.info("這支影片目前沒有任何公開留言。")
        st.stop()

    if gemini_key:
        malicious, clean, summary = analyze_in_batches(
            gemini_key, comments, all_keywords, batch_size=batch_size
        )
    else:
        malicious, clean = f.filter_comments_with_regex_fallback(comments, all_keywords)
        summary = "未提供 Gemini API Key，本次已自動降級為 Regex 關鍵字過濾模式。"

    # ---------------- 雙軌補強：強制補抓「使用者自訂關鍵詞」 ----------------
    if custom_keywords:
        existing_keys = {
            (m.get("channel_id", ""), str(m.get("text", "")).strip())
            for m in malicious
        }
        custom_pattern = re.compile(
            "|".join(re.escape(k) for k in custom_keywords),
            flags=re.IGNORECASE,
        )
        added_count = 0
        for c in comments:
            c_text = str(c.get("text", "")).strip()
            c_key = (c.get("channel_id", ""), c_text)
            if c_key in existing_keys:
                continue
            hit = custom_pattern.search(c_text)
            if hit:
                malicious.append({
                    "author": c.get("author", "未知帳號"),
                    "channel_id": c.get("channel_id", ""),
                    "text": c_text,
                    "matched_keyword": hit.group(0),
                    "ai_reason": "命中使用者自訂關鍵詞（強制標記）",
                })
                existing_keys.add(c_key)
                added_count += 1

        if added_count > 0:
            summary = f"{summary}\n\n（另由規則引擎補抓 {added_count} 則命中自訂關鍵詞的留言）"

    clean_count = max(len(comments) - len(malicious), 0)

    st.session_state["result"] = {
        "video_id": video_id,
        "total": len(comments),
        "clean_count": clean_count,
        "malicious": malicious,
        "summary": summary,
        "custom_keywords": custom_keywords,
        "scraped_count": len(scraped_keywords),
    }

# ---------------- 結果展示與互動覆核 ----------------
if "result" in st.session_state:
    res = st.session_state["result"]
    malicious = res["malicious"]

    st.divider()

    # 統計指標列
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("總留言數（含樓中樓）", res["total"])
    m2.metric("保留正常留言", res["clean_count"])
    m3.metric("AI 標記違規留言", len(malicious))
    ratio = round(len(malicious) / res["total"] * 100, 1) if res["total"] else 0.0
    m4.metric("違規留言佔比", f"{ratio}%")

    # 分頁顯示：輿情摘要 / 人工覆核 / 統計圖表
    tab_summary, tab_review, tab_chart = st.tabs(["AI 輿情摘要", "人工覆核與名單匯出", "統計圖表"])

    with tab_summary:
        st.info(res["summary"])
        st.caption(
            f"本次使用自訂關鍵詞：{res['custom_keywords']} ｜ "
            f"維基百科防詐詞庫載入數：{res['scraped_count']}"
        )

    with tab_review:
        if not malicious:
            st.success("這支影片沒有發現符合屏蔽條件的惡意帳號。")
        else:
            st.write("你可以取消勾選誤判的留言，下方匯出名單會即時更新：")
            df_raw = pd.DataFrame([
                {
                    "確認封鎖": True,
                    "帳號": m["author"],
                    "Channel ID": m.get("channel_id", ""),
                    "原留言（預覽）": format_comment_preview(m["text"]),
                    "命中概念": m.get("matched_keyword", ""),
                    "判定理由": m.get("ai_reason", ""),
                }
                for m in malicious
            ])

            edited_df = st.data_editor(
                df_raw,
                width="stretch",
                hide_index=True,
                column_config={
                    "確認封鎖": st.column_config.CheckboxColumn("確認封鎖", default=True, width="small"),
                    "原留言（預覽）": st.column_config.TextColumn("原留言（預覽）", width="large"),
                    "判定理由": st.column_config.TextColumn("判定理由", width="medium"),
                },
                disabled=["帳號", "Channel ID", "原留言（預覽）", "命中概念", "判定理由"],
            )

            # ---- 摺疊檢視完整留言區（點擊按鈕即可展開查看全文） ----
            st.subheader("完整留言檢視（預設摺疊）")
            long_count = sum(1 for m in malicious if len(str(m["text"]).strip()) > TRUNCATE_LIMIT or "\n" in str(m["text"]))
            st.caption(f"共有 {len(malicious)} 則違規留言（其中 {long_count} 則因過長或含換行已自動摺疊），點擊下方按鈕即可展開完整內容：")

            for i, m in enumerate(malicious, start=1):
                raw_text = str(m["text"]).strip()
                preview = format_comment_preview(raw_text, limit=30)
                is_long = len(raw_text) > TRUNCATE_LIMIT or "\n" in raw_text
                badge = "【過長留言・點此展開】" if is_long else "【點此查看詳情】"

                with st.expander(f"{i}. {m['author']}｜{m.get('matched_keyword', '未分類')}｜{preview}  {badge}", expanded=False):
                    st.markdown(f"**帳號：** `{m['author']}` ｜ **Channel ID：** `{m.get('channel_id', '')}`")
                    st.markdown(f"**命中概念：** {m.get('matched_keyword', '')} ｜ **判定理由：** {m.get('ai_reason', '')}")
                    st.markdown("**完整原留言：**")
                    st.text(raw_text)

            st.divider()

            # ---- 去重整理匯出名單 ----
            confirmed = edited_df[edited_df["確認封鎖"] == True]

            names = []
            cids = []
            for _, row in confirmed.iterrows():
                uname = str(row["帳號"]).strip()
                if uname:
                    formatted = uname if uname.startswith("@") else f"@{uname}"
                    if formatted not in names:
                        names.append(formatted)
                cid = str(row["Channel ID"]).strip()
                if cid and cid not in cids:
                    cids.append(cid)

            name_block = "\n".join(names)
            cid_block = "\n".join(cids)

            c_left, c_right = st.columns(2)
            with c_left:
                st.subheader(f"@username 名單（共 {len(names)} 位）")
                st.code(name_block or "（無選取帳號）", language="text")
                st.download_button(
                    label="下載 @username 名單 (.txt)",
                    data=name_block,
                    file_name=f"blocktube_names_{res['video_id']}.txt",
                    mime="text/plain",
                    disabled=not names,
                )
            with c_right:
                st.subheader(f"Channel ID 名單（防改名，共 {len(cids)} 位）")
                st.code(cid_block or "（無 Channel ID）", language="text")
                st.download_button(
                    label="下載 Channel ID 名單 (.txt)",
                    data=cid_block,
                    file_name=f"blocktube_ids_{res['video_id']}.txt",
                    mime="text/plain",
                    disabled=not cids,
                )

            # BlockTube 專用 JSON 設定檔匯出
            blocktube_payload = {
                "filterData": {
                    "channelId": cids,
                    "channelName": names,
                }
            }
            json_str = json.dumps(blocktube_payload, ensure_ascii=False, indent=2)
            st.download_button(
                label="下載 BlockTube 專用 JSON 設定檔 (.json)",
                data=json_str,
                file_name=f"blocktube_import_{res['video_id']}.json",
                mime="application/json",
                disabled=not (names or cids),
            )

    with tab_chart:
        chart_col1, chart_col2 = st.columns(2)
        with chart_col1:
            st.subheader("留言分類數量")
            df_count = pd.DataFrame({
                "留言數": [res["clean_count"], len(malicious)]
            }, index=["正常留言", "AI 標記違規"])
            st.bar_chart(df_count)

        with chart_col2:
            st.subheader("各命中概念出現次數")
            if malicious:
                concept_counts = pd.Series(
                    [m.get("matched_keyword", "未分類") for m in malicious]
                ).value_counts()
                st.bar_chart(concept_counts)
            else:
                st.caption("目前無違規留言可供統計。")