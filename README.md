## デモ画面

![在留カード・パスポート貸出管理の画面](./demo.png)

## ローカルでの起動

`start-local.cmd` で起動したあと、[ログイン画面](http://127.0.0.1:8090/)を開けます。
# Python + PostgreSQL 个人电脑版（Windows）

这个包只含程序源码、日文界面和测试，不含公司记录、原电脑密码、数据库文件或虚拟环境。首次运行会创建全新的空数据库。原 Java 版数据也不在其中。

## 在自己的 Windows 电脑运行

1. 安装 **Python 3.12 或更新版本**，勾选 Add Python to PATH：https://www.python.org/downloads/windows/
2. 安装 **PostgreSQL 16 或更新版本**，官方 Windows 页面：https://www.postgresql.org/download/windows/ 。默认安装位置即可。安装器创建的默认数据库密码请自己保存；本程序会另外创建独立的本机集群，不需要填写该密码，也不修改安装器创建的默认集群。
3. 将压缩包完整解压到本地固定目录，例如 `C:\Projects\document-loan-python`。不要在 ZIP 内直接运行。
4. 双击 **install.cmd**。首次需要联网下载 Python 依赖，初始化数据库可能需要几分钟。
5. 安装成功后双击 **start-local.cmd**，系统会自动打开浏览器。使用时保持启动窗口打开。也可手动访问 **http://127.0.0.1:8090/**。

试用账号 **demo**，密码 **SchoolDemo-2026!**。这是内置公开演示账号，仅用于个人电脑上的虚拟数据练习。

如果 PostgreSQL 没装在默认位置，在 CMD 中设置其实际 bin 路径后运行安装脚本：

```cmd
set "PG_BIN=D:\PostgreSQL\17\bin"
install.cmd
```

## 使用

- 借出：`2507001在留カードパスポート`
- 归还护照：`2507001 パスポートを返しました`
- 全部归还：`2507001 全部返却`

支持连写、标点分隔、常见中文和日文动作词；不明确的语句会要求确认写法。支持登录、查询、借还历史、防止重复借出。归还期限和逾期提醒尚未实现。

## 文件位置

- app.py：Flask 后台与登录
- commands.py：命令识别
- db.py / schema.sql：PostgreSQL 读写和表结构
- templates / static：日文页面和样式
- local-runtime：在新电脑首次运行时创建，存放独立 PostgreSQL 数据及日志
- .runtime.json：首次生成的新电脑专用随机数据库密码及会话密钥，不要分享或删除

数据库只监听 **127.0.0.1:54329**，网页只监听 **127.0.0.1:8090**。没有创建开机启动服务。网页窗口按 Ctrl+C 停止。数据库如需停止，在本目录 CMD 中按实际安装版本执行：

```cmd
"C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe" -D local-runtime\postgres-python-data -w stop
```

如需同时迁移已有借还记录，请在旧电脑用 pg_dump 导出，再用 pg_restore 恢复到新电脑的独立数据库。公司业务记录只迁移到学校批准的设备。此包未包含 Python/PostgreSQL 安装器。程序曾在原电脑真实 PostgreSQL 上通过 37 项测试，目标电脑的安装需要现场验证。

## 可选：运行测试

```cmd
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -q
```

测试只清理独立的 document_loan_test 数据库。不要将 TEST_DATABASE_URL 配成真实业务数据库。
