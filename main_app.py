### Fab Hold Lot 警报工具 v2.1 - 部门选择版 ###
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import threading
import time
import queue
import oracledb
import json
import os
import base64
import tempfile
from playsound import playsound
import requests
from datetime import datetime

# 从自动生成的文件中导入声音数据
from sound_data import SOUND_DATA_BASE64

# --- 配置信息 ---
DB_CONFIG = {
    'user': 'master',
    'password': 'master',
    'dsn': '10.20.20.130:1521/report'
}
WECOM_WEBHOOK_URL = 'https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=900a7f26-3c02-48f5-aa2f-68d0cbc62584'
STATE_FILE = 'notified_lots.json'
CHECK_INTERVAL_SECONDS = 300  # 5分钟


class App:
    def __init__(self, root):
        self.root = root
        self.root.title("Fab Hold Lot 警报工具 v2.1 - 部门选择版")
        self.root.geometry("600x550")  # 增加了窗口高度以容纳新控件
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        self.is_running = False
        self.worker_thread = None
        self.stop_event = threading.Event()
        self.alert_queue = queue.Queue()

        self.enable_sound = tk.BooleanVar(value=True)
        self.enable_popup = tk.BooleanVar(value=True)
        self.enable_wecom = tk.BooleanVar(value=True)  # 将全局配置保存为实例属性
        self.wecom_webhook_url = WECOM_WEBHOOK_URL

        # --- 新增：定义部门列表和对应的Tkinter变量 ---
        self.departments = ['YE', 'ETCH', 'PHOTO', 'CVD', 'WET', 'PVD', 'IMP', 'FUR', 'BBC', 'NPD_WAT', 'OTHER']
        self.dept_vars = {}
        for dept in self.departments:
            # 默认勾选 YE
            var = tk.BooleanVar(value=(dept == 'YE'))
            self.dept_vars[dept] = var
        # ----------------------------------------------

        self.create_widgets()
        self.process_queue()

    def create_widgets(self):
        control_frame = ttk.LabelFrame(self.root, text="控制面板", padding="10")
        control_frame.pack(padx=10, pady=10, fill="x")
        self.run_button = ttk.Button(control_frame, text="▶ 开始监控", command=self.toggle_monitoring)
        self.run_button.pack(side="left", padx=5)
        sound_check = ttk.Checkbutton(control_frame, text="启用声音提醒", variable=self.enable_sound)
        sound_check.pack(side="left", padx=5)
        popup_check = ttk.Checkbutton(control_frame, text="启用弹窗提醒", variable=self.enable_popup)
        popup_check.pack(side="left", padx=5)
        # --- 2. 新增下面这几行 ---
        wecom_check = ttk.Checkbutton(control_frame, text="启用企业微信提醒", variable=self.enable_wecom)
        wecom_check.pack(side="left", padx=5)

        # --- 新增：创建部门选择区域 ---
        dept_frame = ttk.LabelFrame(self.root, text="监控部门选择", padding="10")
        dept_frame.pack(padx=10, pady=5, fill="x")

        # 将复选框排列成多行多列，更美观
        cols = 5
        for i, dept in enumerate(self.departments):
            row = i // cols
            col = i % cols
            cb = ttk.Checkbutton(dept_frame, text=dept, variable=self.dept_vars[dept])
            cb.grid(row=row, column=col, padx=5, pady=2, sticky='w')
        # -----------------------------------

        log_frame = ttk.LabelFrame(self.root, text="运行日志", padding="10")
        log_frame.pack(padx=10, pady=5, fill="both", expand=True)
        self.log_text = scrolledtext.ScrolledText(log_frame, state='disabled', wrap=tk.WORD, height=15)
        self.log_text.pack(fill="both", expand=True)

        self.status_bar = ttk.Label(self.root, text="状态: 已停止", relief=tk.SUNKEN, anchor="w")
        self.status_bar.pack(side="bottom", fill="x")
        self.update_log("欢迎使用 Hold Lot 警报工具！作者-蔚博\n请选择部门后，点击“开始监控”启动。")

    # --- 新增：获取已选择部门的方法 ---
    def get_selected_departments(self):
        selected = []
        for dept, var in self.dept_vars.items():
            if var.get():
                selected.append(dept)
        return selected

    # ---------------------------------

    def toggle_monitoring(self):
        if not self.is_running:
            # 启动前检查是否选择了部门
            if not self.get_selected_departments():
                messagebox.showwarning("提示", "请至少选择一个需要监控的部门！")
                return
            self.start_monitoring()
        else:
            self.stop_monitoring()

    def start_monitoring(self):
        self.is_running = True
        self.stop_event.clear()
        self.run_button.config(text="■ 停止监控")
        self.status_bar.config(text="状态: 正在运行...")
        self.update_log(f"\n--- 监控服务已启动，监控部门: {', '.join(self.get_selected_departments())} ---")
        # --- 修改：将self (App实例) 传递给后台线程 ---
        self.worker_thread = threading.Thread(target=database_worker, args=(self, self.stop_event, self.alert_queue))
        self.worker_thread.daemon = True
        self.worker_thread.start()

    def stop_monitoring(self):
        self.is_running = False
        self.stop_event.set()
        self.run_button.config(text="▶ 开始监控")
        self.status_bar.config(text="状态: 已停止")
        self.update_log("\n--- 监控服务已停止 ---")

    def update_log(self, message):
        self.log_text.config(state='normal')
        self.log_text.insert(tk.END, f"[{datetime.now().strftime('%H:%M:%S')}] {message}\n")
        self.log_text.see(tk.END)
        self.log_text.config(state='disabled')

    def process_queue(self):
        try:
            message_type, data = self.alert_queue.get_nowait()
            if message_type == "LOG":
                self.update_log(data)
            elif message_type == "ALERT":
                self.trigger_alert(data)
            elif message_type == "STATUS":
                self.status_bar.config(text=f"状态: {data}")
        except queue.Empty:
            pass
        finally:
            self.root.after(100, self.process_queue)

    def trigger_alert(self, new_lots_info):
        self.update_log("检测到警报！正在触发提醒...")
        if self.enable_popup.get(): self.show_popup_alert(new_lots_info)
        if self.enable_sound.get(): self.play_sound()
        # --- 新增：调用企业微信发送功能 ---
        if self.enable_wecom.get(): self.send_wecom_in_thread(new_lots_info)
        # --------------------------------

    def show_popup_alert(self, new_lots_info):
        details = "\n".join([f"  - Lot ID: {lot['LOT_ID']}, Product: {lot['PRODUCT_ID']}" for lot in new_lots_info])
        root_popup = tk.Toplevel(self.root)
        root_popup.withdraw()
        root_popup.attributes('-topmost', True)
        messagebox.showwarning(
            title="新 Hold Lot 警报!",
            message=f"检测到 {len(new_lots_info)} 个新增 Hold Lot！\n\n{details}\n\n请在主程序日志区查看更多信息。",
            parent=root_popup
        )
        root_popup.destroy()

    def play_sound(self):
        try:
            sound_data = base64.b64decode(SOUND_DATA_BASE64)
            with tempfile.NamedTemporaryFile(delete=False, suffix='.mp3', mode='wb') as tmp_file:
                tmp_file.write(sound_data)
                tmp_file_path = tmp_file.name

            playsound(tmp_file_path, block=False)
            os.remove(tmp_file_path)
        except Exception as e:
            self.update_log(f"错误: 播放内置声音失败: {e}")

    def on_closing(self):
        if self.is_running:
            if messagebox.askokcancel("退出", "监控正在运行中，确定要退出吗？"):
                self.stop_monitoring()
                self.root.destroy()
        else:
            self.root.destroy()

    # --- 用这个新版本完整替换掉原来的 send_wecom_notification 函数 ---
    # --- V3 - 终极优化版，请用此版本完整替换 ---
    def send_wecom_notification(self, new_lots_info):
        """格式化消息并发送到企业微信机器人（V3 - 绝对安全截断版）"""
        if not self.wecom_webhook_url or self.wecom_webhook_url == 'YOUR_WEBHOOK_URL_HERE':
            self.update_log("错误: 未配置企业微信 Webhook 地址，跳过发送。")
            return

        # 1. 准备所有文本片段
        header = (f"## <font color=\"warning\">Fab Hold Lot 警报! 🚨</font>\n"
                  f"检测到 **{len(new_lots_info)}** 个新增 Hold Lot，请相关人员注意！")

        all_lot_details = []
        for lot in new_lots_info:
            timestamp_str = lot.get('HOLD_TIMESTAMP').strftime('%H:%M:%S') if lot.get('HOLD_TIMESTAMP') else "N/A"
            reason = str(lot.get('HOLD_REASON', '无')).replace('"', '\\"').replace('\n', ' ')
            all_lot_details.append(
                f"> **Lot ID:** {lot.get('LOT_ID', 'N/A')}\n"
                f"> **部门:** <font color=\"info\">{lot.get('HOLD_DEPARTMENT', 'N/A')}</font>\n"
                f"> **产品:** {lot.get('PRODUCT_ID', 'N/A')}\n"
                f"> **原因:** {reason}\n"
                f"> **时间:** {timestamp_str}"
            )

        # 2. 核心逻辑：逐条累加，实时检查总长度
        # 我们设定一个非常安全的目标长度，比如 3800 字节，为结尾的总结语留足空间
        SAFE_LENGTH_LIMIT = 3800

        content_parts = [header]
        details_shown_count = 0

        for detail in all_lot_details:
            # 尝试把下一条详情放进去
            content_parts.append(detail)

            # 计算当前拼接后的总字节数
            current_byte_length = len("\n\n".join(content_parts).encode('utf-8'))

            if current_byte_length > SAFE_LENGTH_LIMIT:
                # 超长了！把刚刚加进去的那条撤回
                content_parts.pop()
                # 并立刻停止添加更多详情
                break

            # 如果没超长，就成功添加了一条
            details_shown_count += 1

        # 3. 拼接最终内容
        final_content = "\n\n".join(content_parts)

        # 4. 如果有详情被截断，就加上总结语
        if details_shown_count < len(all_lot_details):
            remaining_count = len(all_lot_details) - details_shown_count
            summary = f"\n\n...\n> **以及另外 {remaining_count} 个 Hold Lot。**\n> 完整列表请在桌面监控工具的日志区查看。"
            final_content += summary

        # 5. 构建最终的 payload
        payload = {
            "msgtype": "markdown",
            "markdown": {
                "content": final_content
            }
        }

        try:
            self.update_log("正在发送企业微信通知...")
            response = requests.post(self.wecom_webhook_url, json=payload, timeout=10)
            response.raise_for_status()

            result = response.json()
            if result.get("errcode") == 0:
                self.update_log("企业微信通知发送成功！")
            else:
                self.update_log(f"企业微信通知发送失败: {result.get('errmsg')}")

        except requests.exceptions.RequestException as e:
            self.update_log(f"错误: 发送企业微信通知时发生网络错误: {e}")
        except Exception as e:
            self.update_log(f"错误: 发送企业微信通知时发生未知错误: {e}")

    def send_wecom_in_thread(self, new_lots_info):
        """在一个新线程中发送企业微信通知，防止UI阻塞"""
        thread = threading.Thread(target=self.send_wecom_notification, args=(new_lots_info,))
        thread.daemon = True
        thread.start()

# --- 修改：database_worker 函数签名，增加app参数 ---
# --- 用这个修正后的函数替换您代码中原来的 database_worker 函数 ---
def database_worker(app, stop_event, q):
    """这是在后台线程中运行的数据库监控循环 (v2.2.1 - 修正SQL语法)"""

    # --- 修正：移除了所有不必要的括号 ---
    sql_query_template = """
                SELECT LM.LOT_ID,
                       LM.PRODUCT_ID,
                       LM.STAGE_ID,
                       LM.LOT_QTY1,
                       L.HOLD_TIMESTAMP,
                       CASE
                           WHEN l.reason LIKE 'EAP%' THEN l.reason
                           WHEN l.reason LIKE 'SPC Reason%' THEN SUBSTR(l.REASON, 1, INSTR(l.REASON, '<br>') - 1)
                           ELSE substr(l.reason, instr(l.reason, '.', 1) + 1)
                           END AS HOLD_REASON,
                       nvl(UM.USER_NAME, 'SYSTEM') AS HOLD_USER,
                       -- ######### 修正后的部门判断核心逻辑 #########
                       CASE
                           WHEN l.reason_code IN ('SRCHOLD', 'RRCHOLD') AND instr(l.reason, 'located') > 0 AND
                                instr(l.reason, '_') > 0 AND
                                substr(l.reason, instr(l.reason, 'located') + 15) = 'NTD_ETCH'
                               THEN 'ETCH'
                           WHEN l.reason_code = 'RRCHOLD' AND instr(l.reason, 'located') > 0 AND
                                instr(l.reason, '_') > 0 THEN
                               substr(l.reason,
                                      instr(l.reason, 'located') + 15,
                                      instr(l.reason, '_', -1) - instr(l.reason, 'located') - 15)
                           WHEN l.reason_code = 'SRCHOLD' AND instr(l.reason, 'located') > 0
                               THEN substr(l.reason,
                                           instr(l.reason, 'located') + 15)
                           WHEN l.reason_code = 'SPCHOLD' THEN
                               -- 移除内部括号
                               CASE
                                   WHEN substr(l.reason, instr(l.reason, '(') + 3, 1) = 'C' THEN 'BBC'
                                   WHEN substr(l.reason, instr(l.reason, '(') + 3, 1) = 'A' THEN 'NPD_WAT'
                                   WHEN substr(l.reason, instr(l.reason, '(') + 3, 1) = 'D' THEN 'FUR'
                                   WHEN substr(l.reason, instr(l.reason, '(') + 3, 1) = 'E' THEN 'ETCH'
                                   WHEN substr(l.reason, instr(l.reason, '(') + 3, 1) = 'I' THEN 'IMP'
                                   WHEN substr(l.reason, instr(l.reason, '(') + 3, 1) = 'M' THEN 'PVD'
                                   WHEN substr(l.reason, instr(l.reason, '(') + 3, 1) = 'P' THEN 'PHOTO'
                                   WHEN substr(l.reason, instr(l.reason, '(') + 3, 1) = 'T' THEN 'CVD'
                                   WHEN substr(l.reason, instr(l.reason, '(') + 3, 1) = 'W' THEN 'WET'
                                   WHEN substr(l.reason, instr(l.reason, '(') + 3, 1) = 'Y' THEN 'YE'
                                   ELSE 'OTHER'
                               END
                           ELSE
                               i2.department
                           END AS HOLD_DEPARTMENT
                FROM ods.LOT_WIP_HOLD_MASTER L,
                     ods.LOT_MASTER LM,
                     ods.OPERATION_MASTER OM,
                     ods.PRODUCT_MASTER PM,
                     ods.USER_MASTER UM,
                     ods.INPUT_CODE_DEPARTMENT i2,
                     ods.INPUT_PROJECT Ip,
                     ods.input_department i
                WHERE L.LOT_RRN = LM.LOT_RRN(+)
                  AND L.OPERATION_RRN = OM.OPERATION_RRN(+)
                  AND L.PRODUCT_RRN = PM.PRODUCT_RRN(+)
                  AND L.HOLD_BY = UM.USER_RRN(+)
                  AND L.Reason_Code = i2.REASON_CODE
                  AND i.department = i2.department
                  AND L.LOT_TYPE NOT IN ('C', 'D', 'Z', 'V')
                  AND PM.PRODUCT_ID = Ip.PRODUCT_ID(+)
                """

    while not stop_event.is_set():
        try:
            selected_depts = app.get_selected_departments()

            if not selected_depts:
                q.put(("LOG", "未选择任何部门，跳过本次检查。"))
                stop_event.wait(CHECK_INTERVAL_SECONDS)
                continue

            q.put(("LOG", f"正在检查 {', '.join(selected_depts)} 部门的数据库..."))

            dept_list_str = ", ".join([f"'{d}'" for d in selected_depts])
            # 使用修正后的模板动态构建SQL
            final_sql_query = f"""
                SELECT * FROM ({sql_query_template})
                WHERE HOLD_DEPARTMENT IN ({dept_list_str})
                ORDER BY HOLD_TIMESTAMP DESC
            """

            notified_events = set()
            if os.path.exists(STATE_FILE):
                try:
                    with open(STATE_FILE, 'r', encoding='utf-8') as f:
                        notified_events = set(json.load(f))
                except (json.JSONDecodeError, IOError):
                    q.put(("LOG", f"警告: 状态文件 {STATE_FILE} 读取失败，将重新开始记录。"))
                    notified_events = set()

            current_hold_lots_details_list = []
            with oracledb.connect(user=DB_CONFIG['user'], password=DB_CONFIG['password'],
                                  dsn=DB_CONFIG['dsn']) as connection:
                with connection.cursor() as cursor:
                    cursor.execute(final_sql_query)
                    columns = [d[0] for d in cursor.description]
                    rows_as_tuples = cursor.fetchall()
                    current_hold_lots_details_list = [dict(zip(columns, row)) for row in rows_as_tuples]

            q.put(("LOG", f"数据库中当前有 {len(current_hold_lots_details_list)} 个相关 Hold Lots。"))

            current_hold_event_ids = {
                f"{lot.get('LOT_ID')}_{lot.get('HOLD_TIMESTAMP')}"
                for lot in current_hold_lots_details_list
                if lot.get('LOT_ID') and lot.get('HOLD_TIMESTAMP')
            }

            new_alert_event_ids = current_hold_event_ids - notified_events

            if new_alert_event_ids:
                event_id_map = {f"{lot.get('LOT_ID')}_{lot.get('HOLD_TIMESTAMP')}": lot for lot in
                                current_hold_lots_details_list}
                new_lots_info = [event_id_map[event_id] for event_id in new_alert_event_ids if event_id in event_id_map]

                if new_lots_info:
                    q.put(("LOG", f"--- 发现 {len(new_lots_info)} 个新增 Hold 事件！ ---"))
                    for lot in new_lots_info:
                        timestamp_str = lot.get('HOLD_TIMESTAMP').strftime('%Y-%m-%d %H:%M:%S') if lot.get(
                            'HOLD_TIMESTAMP') else "N/A"
                        q.put(("LOG",
                               f"  > 部门: {lot.get('HOLD_DEPARTMENT')}, Lot ID: {lot.get('LOT_ID')}, Hold 时间: {timestamp_str}"))

                    q.put(("ALERT", new_lots_info))

                    notified_events.update(new_alert_event_ids)
                    with open(STATE_FILE, 'w', encoding='utf-8') as f:
                        json.dump(list(notified_events), f, indent=4)
            else:
                q.put(("LOG", "没有发现新增 Hold 事件。"))

        except oracledb.Error as e:
            q.put(("LOG", f"数据库错误: {e}"))
            q.put(("STATUS", "错误，请检查日志"))
        except Exception as e:
            q.put(("LOG", f"发生未知错误: {e}"))
            q.put(("STATUS", "错误，请检查日志"))

        stop_event.wait(CHECK_INTERVAL_SECONDS)

if __name__ == "__main__":
    root = tk.Tk()
    app = App(root)
    root.mainloop()