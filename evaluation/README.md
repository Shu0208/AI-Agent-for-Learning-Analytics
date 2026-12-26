# 期末版實驗與驗收證據

所有命令從專案根目錄發出，應用程式和 Python 測試都在 Podman 中執行。瀏覽器測試透過本機 Chrome 操作 Web 服務。

## 1. 交付內容與用途

| 檔案 | 可核對內容 |
|---|---|
| [cases.json](cases.json)、[cases.csv](cases.csv) | 固定的 16 份名單、目的、預期及實際功能分、未通過案例、總分、耗時、模型呼叫、額外工具次數與執行編號。 |
| [raw](raw/) | 每列 run 加上 .json 即為原始紀錄。內含學生程式、工具觀察、初稿、複查和結果。 |
| [summary.json](summary.json)、[verification.txt](verification.txt) | 第一次完整批次的統計，以及重新執行封存檔核對的終端輸出。 |
| [dialogue.jsonl](dialogue.jsonl) | 12 輪真實 Ollama 查詢。每列保存模型原始選擇、實際工具、問題、答案和驗收條件。 |
| [tests.txt](tests.txt) | 22 項 Python 單元及整合測試，其中包含真實測試執行器與部分模擬模型回覆。 |
| [browser.txt](browser.txt)、[persistence.txt](persistence.txt) | 21 項瀏覽器操作紀錄與重建容器後的資料讀回結果。 |
| [exceptions](exceptions/) | 額度為零及連線失敗兩筆額外實測，不納入 16 份主實驗。 |
| [history](history/) | 作業二雙語 S03、作業三實驗摘要及兩筆舊版案例，不用來初始化新作業。 |

## 2. 如何重現批改

先執行 [README 的啟動步驟](../README.md)。以下指令都經由 Web 容器執行。

```sh
sh manage.sh test
sh manage.sh exec python evaluation/verify.py
sh manage.sh exec python batch.py --out /tmp/new-run
sh manage.sh exec python evaluation/verify.py /tmp/new-run --write /tmp/new-stats
```

正式案例每份十筆，依學生程式、題目與語言查找驗收檔。核對每筆狀態、有輸出時的字串及功能分；另外檢查分項引用、加總及工具次數。不要以 Python 的 -O 模式執行驗證。新一批的時間和模型行為可變，命令不會用新的結果蓋掉示範資料。

主實驗共 115 次通過、28 次輸出不符、10 次語法錯誤、3 次執行例外及 4 次逾時。各列 verified 欄的 PASS 意指結果符合已知的樣本行為。模型主觀評分沒有獨立教師標準分，請另看[自我評估](../documents/03_自我評估報告.md)。

## 3. 連續查詢的驗收

請在全新的示範資料上測試。若已改分，可在專案目錄的另一個終端機選一組尚未使用的名稱和連接埠。下例會另建服務和獨立資料卷，結束後移除該組容器並保留卷。

```sh
export HW4_NAME=hw4review
export HW4_PORT=18768
sh manage.sh up
sh manage.sh exec python evaluation/dialogue.py
sh manage.sh down
```

[dialogue.py](dialogue.py) 透過容器內 HTTP API，在成績統計示範建立新對話並連續送出 12 題。逐題對照 expected_tool、expected_text 和輪次。主機 Ollama 必須可用，否則部分題目只能依固定規則查詢。完整實驗要一起檢查 model_ok、proposal、tool、matched，不能只看 matched。

| 問題 | 預期 | 本次觀察 |
|---|---|---|
| Q01、Q02 | 全班平均功能分和最多人錯的案例 | 35／60、T07，四份失敗。 |
| Q03 | 延續 T07 比較四份輸出 | 可看到少算一人、只讀第一行、小數格式差異和語法錯誤。 |
| Q04、Q05 | 指定 S04，再只用代詞追問 | 先看到 T03，接著帶入 T05 交叉檢查。 |
| Q06–Q08 | 指定案例、協助及待處理名單 | 三次都列出四份，但採用不同查詢條件。 |
| Q09、Q10 | 查不存在的學生、詢問天氣 | 回覆查無代碼或說明業務範圍。 |
| Q11、Q12 | 教學活動與班級摘要 | 以 T07 設計練習，摘要回到平均功能分 35。 |

12 輪中 8 輪原始工具名稱符合預期，最終查詢條件與答案片段 12 輪均相符。生成的教學提問另受長度、格式、數字及部分主題檢查，品質不在這個通過率內。

## 4. 教師介面重測步驟

請選未修改的示範資料，依下列順序操作。分數修改只代表操作測試。它們不會更動封存的 JSON。

| 編號 | 操作 | 預期結果 |
|---|---|---|
| U01–U03 | 選成績統計，再選 S04，展開測試。 | 共六份，平均功能分 35。S04 暫定 77，T03 實際輸出為 1 60.00 0。 |
| U04–U06 | 查詢常錯測試和 S04，再問如何引導他。篩選需協助。 | 查到 T07，追問仍對應 S04，篩選後四份。 |
| U07–U11 | 試填邊界 11 分，改填 7 分，輸入回饋與理由，確認後下載 CSV 和 JSON，再重新整理。 | 拒絕 11 分。確認後為 74，原始 77 保留。重新整理後仍看到修訂和對話。 |
| U12 | 切到詞頻 S13，補填 12、8、7、4 分。 | 原來只有功能分 48，確認後共 79。 |
| U13–U16 | 另建成績統計作業，同時上傳 S01.py、S04.py。完成後再傳同名 S04.py。 | 可觀察排隊及完成狀態，S04 得 42／60，再次上傳同名檔被拒絕。 |
| U17–U20 | 建立整數加倍題，配分 50、25、10、10、5。十案輸入 0 到 9，輸出兩倍。參考解為 `print(int(input()) * 2)`。先故意把第一案預期設為 1，再修正為 0。上傳同邏輯的 A01.py。 | 先提示 T01 不符，修正後可建題。A01 功能分 50／50，演算法上限 25，能查看自訂題意。 |
| U21 | 視窗調為寬 390 像素。 | 整頁沒有水平溢出。 |

完成後用相同 HW4_NAME 執行 `sh manage.sh up` 重新建置。首次啟動會建立示範紀錄，之後保留資料庫內容。檢查 S04、S13、對話及自訂作業是否可讀回。畫面見[教師工作台](../documents/images/overview.png)與[對話實測](../documents/images/conversation.png)。

## 5. 例外情況

```sh
sh manage.sh exec python grade.py --task 01_scores --sample S03 --max-checks 0 --out /tmp/extra
sh manage.sh exec python grade.py --task 01_scores --sample S01 --ollama-url http://127.0.0.1:1 --out /tmp/extra
```

第一行應得到 needs_review，保留功能分 54。第二行刻意指向容器內不提供模型服務的位址，預期得到 pending、功能分 60，回傳碼為 2。這兩筆都沒有把待評項目當作零分。
