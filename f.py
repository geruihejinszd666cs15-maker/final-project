import os
import re
import sys
import json
import subprocess
import urllib.request
import urllib.parse
import urllib.error

try:
    from bs4 import BeautifulSoup
except ImportError:
    print("[系統提示] 偵測到缺少 beautifulsoup4，正在自動安裝中...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "beautifulsoup4"])
    from bs4 import BeautifulSoup


def load_local_env(filepath=".env"):
    if not os.path.isabs(filepath):
        filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), filepath)
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, val = line.split("=", 1)
                    key = key.strip()
                    if not os.environ.get(key):
                        os.environ[key] = val.strip().strip('"').strip("'")


def extract_video_id(url: str):
    pattern = r"(?:v=|\/|youtu\.be\/|shorts\/)([0-9A-Za-z_-]{11})"
    match = re.search(pattern, url)
    if not match:
        raise ValueError("無效的 YouTube 影片網址格式，請確認後重新輸入。")
    return match.group(1)


def _scrape_single_wiki_scam_page(webpage_url: str, risk_roots: str, ignore_words: set) -> set:
    """從單一維基百科防詐條目完整萃取高風險手法詞彙（支援中英混雜）"""
    extracted = set()
    parsed = urllib.parse.urlsplit(webpage_url)
    encoded_path = urllib.parse.quote(parsed.path)
    safe_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, encoded_path, "variant=zh-tw", parsed.fragment))

    req = urllib.request.Request(
        safe_url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept-Language": "zh-TW,zh;q=0.9"
        }
    )
    html = urllib.request.urlopen(req, timeout=12).read().decode("utf-8")
    soup = BeautifulSoup(html, "html.parser")

    parser_div = soup.find("div", class_="mw-parser-output")
    if not parser_div:
        return extracted

    for noise in parser_div.find_all(
        ["div", "table", "span"],
        class_=["navbox", "reflist", "infobox", "toc", "mw-editsection", "hatnote"]
    ):
        noise.decompose()

    def _is_valid_term(word: str) -> bool:
        return (
            2 <= len(word) <= 16
            and word not in ignore_words
            and not word.isdigit()
            and re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9+_-]+", word)
            and re.search(risk_roots, word, re.IGNORECASE)
        )

    for tag in parser_div.find_all(["h2", "h3", "a", "b"]):
        text = tag.get_text(strip=True)
        if _is_valid_term(text):
            extracted.add(text)

    for li in parser_div.find_all("li"):
        raw_text = li.get_text(" ", strip=True)
        phrases = re.split(r"[、，,：:。；;（）()\[\]\s]+", raw_text)
        for phrase in phrases:
            phrase = phrase.strip()
            if _is_valid_term(phrase):
                extracted.add(phrase)

    return extracted


def fetch_external_bad_words() -> list:
    """純記憶體爬取維基百科防詐詞庫，並內建多分類保底詞彙（詐騙、推銷、仇恨攻擊）"""
    scam_words = {
        "飆股", "帶單", "穩賺", "被動收入", "翻倍", "老師帶",
        "高獲利", "免本金", "日領", "代操", "出金", "刷單", "空投", "殺豬盤",
        "加賴", "加Line", "加V", "加TG", "Telegram", "WhatsApp",
        "點主頁", "看簡介", "私訊領取", "免費領取", "領取資料", "USDT"
    }
    promo_words = {
        "代購", "優惠碼", "折扣連結", "私訊報價", "免費試用",
        "點我連結", "有興趣私", "買一送一", "私訊下單", "限時優惠"
    }
    hate_words = {
        "去死", "垃圾人", "廢物", "腦殘", "白痴", "智障", "滾出", "畜生", "低能"
    }
    word_pool = scam_words | promo_words | hate_words

    target_urls = [
        "https://zh.wikipedia.org/wiki/網路詐騙",
        "https://zh.wikipedia.org/wiki/電信詐騙",
        "https://zh.wikipedia.org/wiki/殺豬盤",
        "https://zh.wikipedia.org/wiki/網路釣魚",
        "https://zh.wikipedia.org/wiki/龐氏騙局"
    ]
    risk_roots = (
        r"(?:騙|骗|詐|诈|釣|钓|盜|盗|駭|骇|偽|伪|假冒|賭|赌|博|賺|赚|錢|钱|幣|币|股|賴|赖|"
        r"分期|中獎|中奖|洗錢|洗钱|殺豬|杀猪|龐氏|庞氏|刷單|刷单|代操|帶單|带单|"
        r"line|tg|telegram|whatsapp|usdt|加v|crypto|phish|scam)"
    )
    ignore_words = {
        "網路詐騙", "网络诈骗", "線上詐騙", "线上诈骗", "電信詐騙", "电信诈骗",
        "詐騙集團", "诈骗集团", "防範詐騙", "防范诈骗", "反詐騙", "反诈骗"
    }

    scraped_count = 0
    for url in target_urls:
        try:
            words = _scrape_single_wiki_scam_page(url, risk_roots, ignore_words)
            word_pool.update(words)
            scraped_count += len(words)
        except Exception as e:
            print(f"[提示] 爬取 {url} 略過（改用內建詞庫）：{e}")

    if scraped_count > 0:
        print(f"  -> 已即時從維基百科萃取並載入 {scraped_count} 個外部詞彙至記憶體！")

    return sorted(list(word_pool))


def _fetch_full_thread_replies(api_key: str, parent_id: str) -> list:
    """當某則主留言底下的回覆超過 5 則時，呼叫 comments.list 完整抓出所有樓中樓回覆"""
    replies = []
    next_token = None
    base_url = "https://www.googleapis.com/youtube/v3/comments"

    while True:
        params = {
            "part": "snippet",
            "parentId": parent_id,
            "maxResults": 100,
            "textFormat": "plainText",
            "key": api_key
        }
        if next_token:
            params["pageToken"] = next_token

        url = f"{base_url}?{urllib.parse.urlencode(params)}"
        req = urllib.request.urlopen(url, timeout=15)
        data = json.loads(req.read().decode("utf-8"))

        for item in data.get("items", []):
            snip = item["snippet"]
            replies.append({
                "author": snip.get("authorDisplayName", "Unknown"),
                "channel_id": snip.get("authorChannelId", {}).get("value", ""),
                "text": snip.get("textDisplay", "")
            })

        next_token = data.get("nextPageToken")
        if not next_token:
            break

    return replies


def fetch_all_comments_native(api_key: str, video_id: str, max_pages: int = 20) -> list:
    """呼叫 YouTube Data API v3 抓取所有分頁留言，並自動補齊超過 5 則的完整樓中樓回覆"""
    all_comments = []
    next_page_token = None
    page_count = 0
    base_url = "https://www.googleapis.com/youtube/v3/commentThreads"

    while page_count < max_pages:
        params = {
            "part": "snippet,replies",
            "videoId": video_id,
            "maxResults": 100,
            "textFormat": "plainText",
            "key": api_key
        }
        if next_page_token:
            params["pageToken"] = next_page_token

        url = f"{base_url}?{urllib.parse.urlencode(params)}"
        req = urllib.request.urlopen(url, timeout=15)
        response = json.loads(req.read().decode("utf-8"))

        for item in response.get("items", []):
            top_comment = item["snippet"]["topLevelComment"]
            top_id = top_comment["id"]
            top_snippet = top_comment["snippet"]
            total_reply_count = item["snippet"].get("totalReplyCount", 0)

            all_comments.append({
                "author": top_snippet.get("authorDisplayName", "Unknown"),
                "channel_id": top_snippet.get("authorChannelId", {}).get("value", ""),
                "text": top_snippet.get("textDisplay", "")
            })

            embedded_replies = item.get("replies", {}).get("comments", [])
            if total_reply_count > len(embedded_replies):
                full_replies = _fetch_full_thread_replies(api_key, top_id)
                all_comments.extend(full_replies)
            else:
                for reply in embedded_replies:
                    rep_snippet = reply["snippet"]
                    all_comments.append({
                        "author": rep_snippet.get("authorDisplayName", "Unknown"),
                        "channel_id": rep_snippet.get("authorChannelId", {}).get("value", ""),
                        "text": rep_snippet.get("textDisplay", "")
                    })

        next_page_token = response.get("nextPageToken")
        page_count += 1
        if not next_page_token:
            break

    return all_comments


def get_available_gemini_models(api_key: str) -> list:
    """優先排列高速 Flash 模型（首選 gemini-3.1-flash-lite），並結合此 API Key 實際支援的模型清單"""
    preferred_order = [
        "gemini-3.1-flash-lite",
        "gemini-3-flash-preview",
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-flash-latest"
    ]
    try:
        url = "https://generativelanguage.googleapis.com/v1beta/models"
        req = urllib.request.Request(url, headers={"x-goog-api-key": api_key})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            available_set = set()
            for m in data.get("models", []):
                methods = m.get("supportedGenerationMethods", [])
                name = m.get("name", "").replace("models/", "")
                if "generateContent" in methods and "flash" in name and "tts" not in name and "image" not in name:
                    available_set.add(name)

            ordered = [m for m in preferred_order if m in available_set]
            for m in sorted(available_set):
                if m not in ordered:
                    ordered.append(m)
            return ordered if ordered else preferred_order
    except Exception:
        return preferred_order


def filter_comments_with_regex_fallback(comments: list, target_keywords: list) -> tuple:
    """降級備援模式"""
    pattern = "|".join(re.escape(k) for k in target_keywords if k)
    malicious_comments = []
    clean_comments = []

    for c in comments:
        match = re.search(pattern, c["text"], re.IGNORECASE)
        if match:
            c["matched_keyword"] = match.group(0)
            c["ai_reason"] = "關鍵字規則直接命中"
            malicious_comments.append(c)
        else:
            clean_comments.append(f"{c['author']}: {c['text']}")

    return malicious_comments, clean_comments


def analyze_and_filter_with_ai_single_call(
    api_key: str, comments: list, target_keywords: list, batch_size: int = 100
) -> tuple:
    """分批進行跨繁簡語意過濾與輿情摘要，遇到逾時或配額滿均自動切換備援模型"""
    keywords_str = "、".join(target_keywords)
    models_to_try = get_available_gemini_models(api_key)

    response_schema = {
        "type": "OBJECT",
        "properties": {
            "malicious_items": {
                "type": "ARRAY",
                "description": "列出所有判定為違規的留言（包含符合目標關鍵字、詐騙導流、垃圾廣告、色情/AV預告、仇恨與惡意人身攻擊）",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "id": {"type": "INTEGER", "description": "留言編號"},
                        "matched_concept": {
                            "type": "STRING",
                            "description": "違規類型（如目標關鍵字、色情/成人內容、人身攻擊、詐騙導流、垃圾廣告）"
                        },
                        "reason": {"type": "STRING", "description": "簡短判定理由（10字內）"}
                    },
                    "required": ["id", "matched_concept", "reason"]
                }
            },
            "summary": {
                "type": "STRING",
                "description": "排除惡意留言後，用繁體中文條列式整理觀眾整體情緒、2~3個核心話題與一句話總結"
            }
        },
        "required": ["malicious_items", "summary"]
    }

    total_comments = len(comments)
    total_batches = (total_comments + batch_size - 1) // batch_size

    all_malicious = []
    all_clean = []
    batch_summaries = []

    for batch_idx in range(total_batches):
        start = batch_idx * batch_size
        end = min(start + batch_size, total_comments)
        batch = comments[start:end]

        print(f"\n  [批次 {batch_idx + 1}/{total_batches}] 正在審查第 {start + 1}～{end} 則留言...")

        formatted_list = "\n".join(
            f"[{i}] {c['author']}: {' '.join(c['text'].split())[:500]}"
            for i, c in enumerate(batch)
        )

        prompt = (
            "你是一個精準的 YouTube 留言區審查與輿情分析系統。請一次完成兩項任務：\n"
            "【任務一：找出違規留言】\n"
            "檢查以下留言，挑出符合【目標屏蔽關鍵字】或屬於下列任一違規行為的項目（每筆都要填入 id、matched_concept 與 reason）：\n"
            "1. 目標關鍵字語意：自動跨繁簡體、外語同義詞與語意概念判斷（如目標為『垃圾』或『爛』，出現簡體、嘲諷貶低或同義詞均算符合）。\n"
            "2. 詐騙與導流：誘導點擊主頁／連結、加 Line/TG/WhatsApp/微信、宣稱穩賺不賠、代操、刷單、免費領飆股或空投等（含諧音與符號變形，如『➕L1ne』、『加 賴』、『加V』）。\n"
            "3. 垃圾廣告與推銷：與影片主題無關的賣貨、優惠碼、拉群、機器人重複洗版宣傳。\n"
            "4. 色情、成人與不當引流：即使沒有附帶連結或聯絡方式，只要出現明顯的成人影片（AV）片單預告、片商／女優宣傳、露骨或性暗示標題描述（如禁慾、下藥、誘惑、潛規則等），皆算違規。\n"
            "5. 仇恨、歧視與惡意攻擊：針對個人或特定族群的侮辱、貶低、煽動對立或惡意人身攻擊；即使沒有髒話、且夾帶客套話或推測語氣（如『有一說一』、『感覺不知道是智商有問題』），只要實質在貶低他人智力、人格或進行陰陽怪氣的嘲諷，仍應判定為違規。\n"
            "6. 排除誤殺：僅在網友是在「維護正面立場」、「提醒大家小心詐騙」、「針對事件或作品本身的理性批評（不攻擊個人智商或人格）」或「正常客觀討論」時，才不可列入違規。\n\n"
            "【任務二：生成淨化後輿情摘要】\n"
            "針對其餘正常網友留言，用繁體中文條列式整理出：\n"
            "1. 觀眾對影片的整體情緒與風向\n"
            "2. 留言區最常討論的 2~3 個核心話題\n"
            "3. 一句話總結觀眾回饋\n\n"
            f"【目標屏蔽關鍵字】：{keywords_str}\n\n"
            f"【本批留言清單】：\n{formatted_list}"
        )

        payload = json.dumps({
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": response_schema,
                "temperature": 0.1
            }
        }).encode("utf-8")

        batch_success = False
        last_error = ""

        for model_name in models_to_try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}
            try:
                print(f"    -> 透過 {model_name} 進行語意審查...")
                req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=90) as resp:
                    result = json.loads(resp.read().decode("utf-8"))
                    parsed_json = json.loads(result["candidates"][0]["content"]["parts"][0]["text"])

                    malicious_map = {item["id"]: item for item in parsed_json.get("malicious_items", [])}
                    unflagged_comments = []

                    for i, c in enumerate(batch):
                        if i in malicious_map:
                            info = malicious_map[i]
                            c["matched_keyword"] = info.get("matched_concept", "AI語意命中")
                            c["ai_reason"] = info.get("reason", "語意符合關鍵字")
                            all_malicious.append(c)
                        else:
                            unflagged_comments.append(c)

                    # Regex 雙軌補強：補抓本批 AI 遺漏但明確命中關鍵詞的留言
                    if unflagged_comments:
                        regex_mal, batch_clean = filter_comments_with_regex_fallback(
                            unflagged_comments, target_keywords
                        )
                        all_malicious.extend(regex_mal)
                        all_clean.extend(batch_clean)

                    summary_text = parsed_json.get("summary", "").strip()
                    if summary_text:
                        batch_summaries.append((batch_idx + 1, summary_text))

                    batch_success = True
                    break

            except urllib.error.HTTPError as e:
                last_error = f"HTTP {e.code} ({model_name})"
                print(f"    [提示] {model_name} 暫時無法使用 (HTTP {e.code})，自動切換備援模型...")
                continue
            except Exception as e:
                last_error = f"{type(e).__name__}: {e} ({model_name})"
                print(f"    [提示] {model_name} 連線異常 ({e})，自動切換備援模型...")
                continue

        if not batch_success:
            print(f"    [警告] 第 {batch_idx + 1} 批所有模型皆無法呼叫 ({last_error})，本批自動降級為 Regex 過濾。")
            mal_fb, clean_fb = filter_comments_with_regex_fallback(batch, target_keywords)
            all_malicious.extend(mal_fb)
            all_clean.extend(clean_fb)

    if not batch_summaries:
        final_summary = "[提示] 因 Gemini 連線逾時或免費版配額已滿，本次略過 AI 輿情摘要。"
    elif len(batch_summaries) == 1:
        final_summary = batch_summaries[0][1]
    else:
        final_summary = "\n\n".join(f"【第 {idx} 批摘要】\n{text}" for idx, text in batch_summaries)

    return all_malicious, all_clean, final_summary


def export_blocktube_names(video_id: str, blocked_dict: dict) -> tuple:
    """僅匯出純 @username 清單（一行一個），方便直接全選複製貼入 BlockTube 的 [Channel name] 分頁"""
    name_lines = []
    for info in blocked_dict.values():
        uname = info["username"].strip()
        if uname:
            formatted = uname if uname.startswith("@") else f"@{uname}"
            if formatted not in name_lines:
                name_lines.append(formatted)

    name_block = "\n".join(name_lines)
    script_dir = os.path.dirname(os.path.abspath(__file__))
    filename = os.path.join(script_dir, f"blocktube_names_{video_id}.txt")
    with open(filename, "w", encoding="utf-8") as f:
        f.write(name_block + "\n")

    return filename, name_block


def main():
    load_local_env()
    youtube_api_key = os.environ.get("YOUTUBE_API_KEY")
    gemini_api_key = os.environ.get("GEMINI_API_KEY")

    print("==================================================")
    print("   YouTube 留言區 AI 語意淨化器 & BlockTube 名單生成器")
    print("==================================================")

    if not youtube_api_key:
        youtube_api_key = input("請貼上您的 YouTube Data API Key: ").strip()
    if not gemini_api_key:
        gemini_api_key = input("請貼上您的 Gemini API Key (若無將自動降級為關鍵字模式): ").strip()

    while True:
        video_url = input("\n請貼入 YouTube 影片連結 (輸入 q 離開): ").strip()
        if video_url.lower() == "q":
            return
        try:
            video_id = extract_video_id(video_url)
            break
        except ValueError as e:
            print(f"[輸入錯誤] {e}")

    kw_input = input("請輸入要屏蔽的關鍵詞（支援逗號或頓號分隔，AI 將自動跨繁簡與同義詞判斷）: ").strip()
    custom_keywords = [k.strip() for k in re.split(r"[,，、;；\"'/／]+", kw_input) if k.strip()]

    use_crawler = input("是否啟用 Beautiful Soup 自動爬取維基百科防詐詞庫？(Y/N): ").strip().upper()
    scraped_keywords = []
    if use_crawler == "Y":
        print("正在透過 Beautiful Soup 爬取維基百科五個防詐條目詞庫（純記憶體載入）...")
        scraped_keywords = fetch_external_bad_words()
        print(f"已載入 {len(scraped_keywords)} 個防詐參考詞彙至記憶體。")

    all_keywords = list(set(custom_keywords + scraped_keywords))
    if not all_keywords:
        print("[錯誤] 您未輸入任何關鍵詞，程式結束。")
        return

    print(f"自訂核心關鍵詞：{custom_keywords}")

    print("\n正在透過 YouTube Data API 讀取影片全部留言（含完整樓中樓展開）...")
    try:
        comments = fetch_all_comments_native(youtube_api_key, video_id)
    except Exception as e:
        print(f"[錯誤] 讀取 YouTube 留言失敗，請檢查 API Key 或影片權限：{e}")
        return

    print(f"共讀取到 {len(comments)} 則公開留言（含完整樓中樓回覆）。")

    if gemini_api_key:
        print("\n[AI 單次全片過濾模式] 正在呼叫 Gemini 同步進行跨繁簡語意比對與輿情摘要...")
        malicious_comments, clean_comments, summary = analyze_and_filter_with_ai_single_call(
            gemini_api_key, comments, all_keywords
        )
        
    else:
        print("\n[規則降級模式] 未設定 Gemini Key，改用原生 Regex 進行關鍵字比對...")
        malicious_comments, clean_comments = filter_comments_with_regex_fallback(comments, all_keywords)
        summary = "[提示] 未設定 GEMINI_API_KEY，略過 AI 輿情摘要功能。"
        

    blocked_accounts = {}
    for m in malicious_comments:
        cid = m["channel_id"] or m["author"]
        if cid and cid not in blocked_accounts:
            blocked_accounts[cid] = {
                "username": m["author"],
                "matched_concept": m.get("matched_keyword", "關鍵字命中"),
                "ai_reason": m.get("ai_reason", ""),
                "text": m.get("text", "")
            }

    print("\n--------------------------------------------------")
    print(f"過濾完成！保留 {len(clean_comments)} 則正常留言，確認攔截 {len(blocked_accounts)} 位惡意用戶。")
    if blocked_accounts:
        out_file, name_block = export_blocktube_names(video_id, blocked_accounts)
        print(f"\n[已儲存純文字名單]：{out_file}")
        print("\n--- 複製下方帳號貼入 BlockTube [Channel name] 分頁 ---")
        print(name_block)
        print("----------------------------------------------------")
        print("※ 貼上後點擊下方 [✓ SAVE] 按鈕，回 YouTube 按 F5 即可生效。")
        print("\n--- 被攔截帳號的留言明細 ---")
        for cid, info in blocked_accounts.items():
            clean_text = " ".join(info["text"].split())  # 壓平換行方便閱讀
            print(f"帳號：{info['username']} ｜類型：{info['matched_concept']} ｜理由：{info['ai_reason']}")
            print(f"內容：{clean_text}\n")
        print("----------------------------")
    else:
        print("太棒了！這支影片沒有發現符合屏蔽條件的惡意帳號。")

    print("\n--------------------------------------------------")
    print("【AI 輿情摘要報告】")
    print(summary)
    print("==================================================")


if __name__ == "__main__":
    main()