#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
今日头条微头条自动发布脚本（Skill 版）
功能：自动生成文案 + 上传图片 + 发布到今日头条
"""

import os
import random
import asyncio
import json
import base64
from datetime import datetime
from playwright.async_api import async_playwright
from openai import OpenAI

# ================== 配置（从环境变量读取） ==================

# 从环境变量读取敏感信息
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY")
if not DEEPSEEK_API_KEY:
    raise ValueError("请设置环境变量 DEEPSEEK_API_KEY")

# 支持自定义路径（从环境变量读取，若无则使用默认值）
IMAGE_FOLDER = os.environ.get("TOUTIAO_IMAGE_FOLDER", "./images")
COOKIE_FILE = os.environ.get("TOUTIAO_COOKIE_FILE", "./toutiao_cookie.json")
COUNT_FILE = os.environ.get("TOUTIAO_COUNT_FILE", "./published_count.txt")

# 发布配置
MAX_POSTS_PER_DAY = int(os.environ.get("TOUTIAO_MAX_POSTS", "6"))
MIN_INTERVAL_MIN = int(os.environ.get("TOUTIAO_MIN_INTERVAL", "30"))
MAX_INTERVAL_MIN = int(os.environ.get("TOUTIAO_MAX_INTERVAL", "56"))
HEADLESS = os.environ.get("TOUTIAO_HEADLESS", "true").lower() == "true"

# =========================================================

client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url="https://api.deepseek.com")


def get_today_published():
    """获取今日已发布数量"""
    today = datetime.now().date().isoformat()
    if os.path.exists(COUNT_FILE):
        with open(COUNT_FILE, "r") as f:
            data = f.read().strip()
            if data.startswith(today):
                return int(data.split(",")[1])
    return 0


def save_today_published(count):
    """保存今日已发布数量"""
    today = datetime.now().date().isoformat()
    os.makedirs(os.path.dirname(COUNT_FILE) or ".", exist_ok=True)
    with open(COUNT_FILE, "w") as f:
        f.write(f"{today},{count}")


def generate_content() -> str:
    """生成微头条文案"""
    prompt = (
        "你是一个今日头条微头条创作者。请写一段150-200字的微头条，内容是：身边一位高学历朋友（名校毕业/重点班老师/大厂程序员）被一道小学数学题难住，最后被孩子或亲戚轻松吐槽的故事。\n"
        "严格按照以下三段式输出，不要添加额外解释：\n\n"
        "第一段（人设+冲突+对话）：用一个具体的朋友/同事/亲戚为主角，突出'高学历 vs 小学题'的反差，结尾是孩子一句让朋友无语的话。\n"
        "第二段（题目描述+难度挑战）：只需要描述图片中有一道小学数学题，并写出挑战语，不要写出具体的数学算式或数字。挑战语随机使用不同风格。\n"
        "第三段（互动引导）：直接鼓励用户在评论区写出答案。\n\n"
        "注意：不要使用方括号或#话题#。直接输出纯文本，段落之间用空行分隔。"
    )
    try:
        response = client.chat.completions.create(
            model="deepseek-v4-flash",
            messages=[{"role": "user", "content": prompt}],
            temperature=1.2,
            max_tokens=400,
        )
        content = response.choices[0].message.content.strip()
        print(f"[{datetime.now()}] 文案生成成功: {content[:50]}...")
        return content
    except Exception as e:
        print(f"生成失败: {e}")
        return "今天天气真好，随手拍了一张照片，分享给大家。"


def select_random_image():
    """随机选择一张图片"""
    if not os.path.isdir(IMAGE_FOLDER):
        print(f"图片文件夹不存在: {IMAGE_FOLDER}")
        return None
    files = [f for f in os.listdir(IMAGE_FOLDER) if f.lower().endswith(('.png', '.jpg', '.jpeg'))]
    if not files:
        print("图片文件夹为空")
        return None
    img = os.path.join(IMAGE_FOLDER, random.choice(files))
    print(f"选中图片: {img}")
    return img


async def load_cookies(context):
    """加载保存的登录态"""
    if os.path.exists(COOKIE_FILE):
        with open(COOKIE_FILE, "r") as f:
            cookies = json.load(f)
        await context.add_cookies(cookies)
        return True
    return False


async def publish(content: str):
    """执行发布"""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=HEADLESS, args=['--no-sandbox'])
        context = await browser.new_context()

        if await load_cookies(context):
            print("已加载保存的登录态")
        else:
            print("未找到登录态，请确保 cookie 文件存在")
            await browser.close()
            return

        page = await context.new_page()
        print("步骤1: 访问头条创作平台...")
        await page.goto("https://mp.toutiao.com/profile_v4/index")
        await asyncio.sleep(2)

        if "login" in page.url:
            print("登录态失效，请重新生成 cookie")
            await browser.close()
            return

        print("步骤2: 点击「微头条」标签...")
        await page.click("text=微头条")
        await asyncio.sleep(2)

        # 上传图片
        img_path = select_random_image()
        if img_path:
            print("步骤3: 尝试拖拽上传图片...")
            try:
                with open(img_path, "rb") as f:
                    img_data = base64.b64encode(f.read()).decode()
                ext = os.path.splitext(img_path)[1].lower()
                mime = "image/jpeg" if ext in ['.jpg', '.jpeg'] else "image/png"
                filename = os.path.basename(img_path)

                drag_script = f"""
                    (function() {{
                        var editor = document.querySelector('[contenteditable="true"]');
                        if (!editor) {{ console.log("未找到编辑器"); return false; }}
                        function base64ToBlob(base64, mime) {{
                            var byteCharacters = atob(base64);
                            var byteNumbers = new Array(byteCharacters.length);
                            for (var i = 0; i < byteCharacters.length; i++) {{
                                byteNumbers[i] = byteCharacters.charCodeAt(i);
                            }}
                            var byteArray = new Uint8Array(byteNumbers);
                            return new Blob([byteArray], {{type: mime}});
                        }}
                        var blob = base64ToBlob("{img_data}", "{mime}");
                        var file = new File([blob], "{filename}", {{type: "{mime}"}});
                        var dt = new DataTransfer();
                        dt.items.add(file);
                        var dragEnter = new DragEvent('dragenter', {{ dataTransfer: dt, bubbles: true, cancelable: true }});
                        var dragOver = new DragEvent('dragover', {{ dataTransfer: dt, bubbles: true, cancelable: true }});
                        var drop = new DragEvent('drop', {{ dataTransfer: dt, bubbles: true, cancelable: true }});
                        editor.dispatchEvent(dragEnter);
                        editor.dispatchEvent(dragOver);
                        editor.dispatchEvent(drop);
                        return true;
                    }})();
                """
                result = await page.evaluate(drag_script)
                if result:
                    print("✓ 图片已通过拖拽上传")
                else:
                    file_input = await page.query_selector('input[type="file"]')
                    if file_input:
                        await file_input.set_input_files(img_path)
                        print("✓ 通过 file input 上传成功")
                await asyncio.sleep(2)
            except Exception as e:
                print(f"上传图片出错: {e}")
        else:
            print("未找到本地图片，跳过")

        # 填写文案
        print("步骤4: 填写文案...")
        editor = await page.wait_for_selector("div[contenteditable='true']", timeout=10000)
        await editor.fill(content)
        print("文案已填写")
        await asyncio.sleep(1)

        # 关闭可能残留的面板
        await page.keyboard.press("Escape")
        await asyncio.sleep(1)

        # 发布
        print("步骤5: 点击「发布」按钮...")
        try:
            await page.click("button:has-text('发布')", timeout=5000)
        except:
            await page.evaluate("""
                () => {
                    const btn = Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === '发布');
                    if (btn) btn.click();
                }
            """)
            print("使用 JS 强制点击发布按钮")
        print(f"[{datetime.now()}] 已点击发布按钮")
        await asyncio.sleep(5)
        print(f"[{datetime.now()}] ✅ 发布完成")
        await browser.close()


async def job():
    """主循环任务"""
    published = get_today_published()
    if published >= MAX_POSTS_PER_DAY:
        print(f"今日已达上限 {MAX_POSTS_PER_DAY} 条，停止发布")
        return
    print(f"[{datetime.now()}] 开始自动化发布（今日已发 {published} 条）")
    content = generate_content()
    await publish(content)
    save_today_published(published + 1)
    next_wait = random.randint(MIN_INTERVAL_MIN, MAX_INTERVAL_MIN)
    print(f"下一次发布将在 {next_wait} 分钟后执行")
    await asyncio.sleep(next_wait * 60)
    await job()


async def main():
    print("=" * 60)
    print("今日头条微头条自动发布 Skill v1.0")
    print(f"图片文件夹: {IMAGE_FOLDER}")
    print(f"Cookie 文件: {COOKIE_FILE}")
    print(f"每日上限: {MAX_POSTS_PER_DAY} 条")
    print("=" * 60)
    await job()


if __name__ == "__main__":
    asyncio.run(main())