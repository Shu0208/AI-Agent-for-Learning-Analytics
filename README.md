# 程式作業批改與學習診斷 AI Agent

黃書庭　711583117　｜　AI Agent 期末專案

學生把「60 分起及格」寫成「超過 60 分才及格」，十個測試仍有七個通過。教師在瀏覽器問「S04 錯在哪裡？」就能看到只輸入 60 時的結果。再問「該如何引導他？」時，系統沿用上一輪的代碼，找出另一筆測試，讓學生自己核對差在哪一欄。

[專案規劃書](documents/01_專案規劃書.md) · [技術報告](documents/02_技術報告.md) · [自我評估](documents/03_自我評估報告.md) · [測試與驗收證據](evaluation/README.md)

![教師批改台與實際對話](documents/images/conversation.png)

## 1. 安裝與啟動

主機只需 [Podman](https://podman.io/docs/installation)、[Ollama](https://ollama.com/download)、瀏覽器與可執行 sh 的終端機。所有專案 Python 程式，包括 Web、批改、測試、資料庫、查詢、驗證及匯出，都在 Podman 執行。瀏覽器顯示畫面、接受輸入，主機的 manage.sh 只管理 Podman。主機無須安裝 Python、Node.js、資料庫或 Compose。

1. 解壓縮，在有 `manage.sh` 的 HW4 目錄開啟終端機。以下指令以 macOS 為例。
2. 開啟 Ollama 應用程式。若只安裝命令列版本，可在另一個終端機執行 `ollama serve`。首次使用取回模型，已安裝時可略過下載。
3. 查詢 Podman 虛擬機。只有清單空白時才需要 `podman machine init`。若已在執行，略過啟動指令。原生 Linux 不需要 machine 步驟。

```sh
ollama pull llama3.2:3b
ollama list
podman machine list
podman machine start
sh manage.sh up
```

最後一行自動建置三個映像、建立持久化儲存卷、啟動服務並檢查容器連線。首次建置需要網路下載 Python 基底映像。已有映像及模型時可離線重建。健康檢查出現 `"status": "ok"` 後開啟 **[http://127.0.0.1:8765](http://127.0.0.1:8765)**。健康檢查確認 Web、資料庫與執行器通訊正常。要驗證模型，請在教師助理送出問題或實際批改一份程式。

### 常用操作

| 指令 | 用途 |
|---|---|
| `sh manage.sh build` | 只建置映像。 |
| `sh manage.sh up` | 建置並重建服務，保留同一組資料卷。請等批次結束再更新。 |
| `sh manage.sh status` | 查看三個容器和本機連接埠。 |
| `sh manage.sh test` | 在 Web 容器內執行單元測試與執行器整合測試。 |
| `sh manage.sh down` | 移除這組服務容器，保留作業、成績、覆核及對話資料。 |

### 設定與依賴

可使用預設值，無須金鑰或 .env。若自行設定，請在同一個終端機以 `export` 設定後再啟動。預設的 `HW4_NAME` 也決定資料卷名稱，換名稱會得到一套獨立資料。

| 變數 | 預設 | 說明 |
|---|---|---|
| HW4_NAME | hw4 | 容器、映像和資料卷前綴。操作同一套服務時請保持一致。 |
| HW4_PORT | 8765 | 網頁只綁定主機 127.0.0.1。 |
| GRADER_MODEL | llama3.2:3b | 容器呼叫的本機模型。更換模型可能改變決策與分項。 |
| GRADER_OLLAMA_URL | http://host.containers.internal:11434 | 容器能存取的 Ollama 位址。容器中的 localhost 指向容器本身。 |

實測平台為 macOS arm64、Podman 6.0.2、Ollama 0.40.16，模型 ID 前綴 a80c4f17acd5。三個容器共用 docker.io/library/python:3.12-slim 基底，僅使用標準函式庫。[Containerfile](Containerfile) 定義三個建置目標，[requirements.txt](requirements.txt) 說明相依性。

## 2. 先操作示範資料

第一次啟動會從 [16 份實測紀錄](evaluation/raw/) 建立三個示範作業，不必等待重新批改。每次對話都會實際呼叫 Ollama。示範作業也會保存修改，建議另外建立新作業練習上傳。

1. 選「成績統計 · 示範」。首次載入有六份作業，平均功能分 35／60。問「哪個測試最多人出錯？」應看到 T07 和四個代碼。
2. 追問「這四個人的錯誤都一樣嗎？」比較四份輸出，再問「S04 錯在哪裡？」。點回答底下的 S04 查看學生程式與決策。
3. 展開「測試紀錄」。T03 輸入 60，預期為 `1 60.00 1`，實際為 `1 60.00 0`。第 7 行排除了剛好 60 分的成績。
4. 可試著把邊界處理從 10 分調至 7 分，修改評語並填寫理由，按「確認並儲存」。系統保留原始 77 分，另存教師確認的 74 分。這是操作範例。
5. 「匯出 CSV」包含目前作業全部學生的最新狀態及分數；未完成的分數留空。「下載完整紀錄」取得本題 JSON，包含原始程式、測試、對話和覆核歷程。這是查核檔，目前沒有匯回介面。

## 3. 批改自己的程式

按「建立作業」，可選成績統計、停車費或最高詞頻及批改語言。也能選「自訂題目」輸入繁中題意、規準、五項配分、十個正式測試與至多三筆補測。功能分須為 10 的倍數，五項為正整數且總和為 100。可勾選邊界案例。參考解為選填，若有提供，所有案例都必須通過才會建題。建立後題目固定，修改規準請另開作業。

按「匯入程式」，一次可選 1–40 份非空 UTF-8 Python 單檔，每份至多 16 KiB。使用標準函式庫、標準輸入與輸出。檔名不含副檔名的部分就是學生代碼，可用中文字、英數字、底線或連字號，長度最多 48，同一份作業內不可重複。可先上傳 [S01.py](grading_lab/zh-Hant/01_scores/submissions/S01.py) 與 [S04.py](grading_lab/zh-Hant/01_scores/submissions/S04.py) 測試成績統計。兩份的功能分應分別為 60、42。

作業按順序執行，頁面自動刷新進度。若有待重試、待補評或部分評分的上傳作業，可按「重新批改」。重新批改會另存前次結果。需交不同版本的程式時，請另取代碼或另建作業，避免混淆。

## 4. 重現實驗

在服務運作時執行。下列 Python 指令全部透過 Podman 進入 Web 容器。

```sh
sh manage.sh test
sh manage.sh exec python evaluation/verify.py
sh manage.sh exec python grade.py --task 01_scores --sample S04
sh manage.sh exec python batch.py --out /tmp/recheck
sh manage.sh exec python evaluation/verify.py /tmp/recheck --write /tmp/metrics
```

預期第一行跑完 22 項測試並顯示 OK。第二行核對封存資料。第三行 S04 為七案通過、功能分 42。第四行重跑 16 份，最後一行核對新結果。若批次中斷，可在第四行加 `--resume` 略過同題、同語言、同檔名與內容已完成的建議或暫定成績。改過模型或規準請換新目錄。

命令列結果保存在容器暫存區，不會寫入教師班級。欲留存，可在重建前執行 `podman cp hw4-web:/tmp/recheck ./runs`。有改 HW4_NAME 時需調整容器名稱。要重跑對話驗收，請依[驗收說明](evaluation/README.md)使用全新資料卷，避免教師改分影響預期答案。

## 5. 常見問題

| 狀況 | 處理方式 |
|---|---|
| Podman 連線失敗 | 確認 `podman info`。macOS 檢查虛擬機狀態。 |
| 網頁無法開啟 | 用 `sh manage.sh status` 和 `podman logs hw4-web` 查看服務。若連接埠占用，可先 `export HW4_PORT=8766` 再啟動。 |
| 模型無法回覆 | 確認 `ollama list`、模型名稱和容器到 Ollama 的位址。修復後重試。只在複查中斷時，系統可保留有效初稿並標示待核對。 |
| 測試服務或資料庫異常 | 查看 `podman logs hw4-runner` 和 `podman logs hw4-db`。用同一前綴重新執行 up。 |
| 查到先前的調分或對話 | 這些資料已寫入資料卷。「新對話」切換上下文，原對話仍可在完整紀錄查到。要從初始示範重新開始，請用另一個前綴與可用連接埠。 |
| 待補評而沒有總分 | 查看決策與測試。功能分已取得時，可由教師補齊四項，系統不會把缺項算作零分。 |

本系統供單一教師在自己的電腦示範，沒有多使用者登入。請勿對外開放服務，勿將真實學生資料、下載的完整紀錄或資料卷上傳至公開儲存庫。容器限制能降低執行風險，尚未驗證能安全處理刻意對抗隔離的程式。
