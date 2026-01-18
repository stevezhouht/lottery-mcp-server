"""
彩票数据查询 MCP 服务器
提供双色球和大乐透的数据更新、开奖查询、中奖判断功能
"""
import json
import os
import random
import time
from datetime import datetime
from typing import Any
import requests
from mcp.server.fastmcp import FastMCP

# 创建 MCP 服务器
mcp = FastMCP("lottery-server")

API_URL = "https://jc.zhcw.com/port/client_json.php"

HEADERS = {
    'Accept': '*/*',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    'Cache-Control': 'no-cache',
    'Referer': 'https://www.zhcw.com/',
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
}

# 数据库路径，可通过环境变量配置
DATA_DIR = os.environ.get('LOTTERY_DATA_DIR', os.path.expanduser('~/lottery_data'))

LOTTERY_CONFIG = {
    'double_ball': {
        'lottery_id': '1',
        'db_file': 'double_ball_db.json',
        'name': '双色球'
    },
    'super_lotto': {
        'lottery_id': '281',
        'db_file': 'supper_lotto_db.json',
        'name': '大乐透'
    }
}

def get_db_path(lottery_type: str) -> str:
    """获取数据库文件路径"""
    os.makedirs(DATA_DIR, exist_ok=True)
    return os.path.join(DATA_DIR, LOTTERY_CONFIG[lottery_type]['db_file'])

def load_db(db_path: str) -> dict:
    if os.path.exists(db_path):
        try:
            with open(db_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {}
    return {}

def save_db(db: dict, db_path: str):
    with open(db_path, 'w', encoding='utf-8') as f:
        json.dump(db, f, ensure_ascii=False, indent=2)


def fetch_lottery_data(lottery_id: str, page_num: int = 1, page_size: int = 30) -> list:
    callback = f"jQuery{random.randint(10000000000, 99999999999)}_{int(time.time()*1000)}"
    params = {
        'callback': callback,
        'transactionType': '10001001',
        'lotteryId': lottery_id,
        'issueCount': '50',
        'pageNum': str(page_num),
        'pageSize': str(page_size),
        'tt': str(random.random()),
        '_': str(int(time.time() * 1000))
    }
    try:
        response = requests.get(API_URL, headers=HEADERS, params=params, timeout=15)
        text = response.text
        if text.startswith('jQuery'):
            start, end = text.find('('), text.rfind(')')
            if start != -1 and end != -1:
                data = json.loads(text[start + 1:end])
                return data.get('data', [])
        return []
    except Exception as e:
        return []

def parse_double_ball(record: dict) -> dict | None:
    front = record.get('frontWinningNum', '')
    back = record.get('backWinningNum', '')
    if not front or not back:
        return None
    red = sorted([int(x) for x in (front.split() if ' ' in front else front.split(','))])
    return {"period": record.get('issue', ''), "red": red, "blue": int(back.strip())}

def parse_super_lotto(record: dict) -> dict | None:
    front = record.get('frontWinningNum', '')
    back = record.get('backWinningNum', '')
    if not front or not back:
        return None
    f = sorted([int(x) for x in (front.split() if ' ' in front else front.split(','))])
    b = sorted([int(x) for x in (back.split() if ' ' in back else back.split(','))])
    return {"period": record.get('issue', ''), "front": f, "back": b}

def check_double_ball_prize(my_red: list, my_blue: int, draw_red: list, draw_blue: int) -> tuple:
    red_match = len(set(my_red) & set(draw_red))
    blue_match = (my_blue == draw_blue)
    
    if red_match == 6 and blue_match:
        return "一等奖", red_match, blue_match
    elif red_match == 6:
        return "二等奖", red_match, blue_match
    elif red_match == 5 and blue_match:
        return "三等奖", red_match, blue_match
    elif (red_match == 5) or (red_match == 4 and blue_match):
        return "四等奖", red_match, blue_match
    elif (red_match == 4) or (red_match == 3 and blue_match):
        return "五等奖", red_match, blue_match
    elif blue_match:
        return "六等奖", red_match, blue_match
    return "未中奖", red_match, blue_match

def check_super_lotto_prize(my_front: list, my_back: list, draw_front: list, draw_back: list) -> tuple:
    front_match = len(set(my_front) & set(draw_front))
    back_match = len(set(my_back) & set(draw_back))
    
    if front_match == 5 and back_match == 2:
        return "一等奖", front_match, back_match
    elif front_match == 5 and back_match == 1:
        return "二等奖", front_match, back_match
    elif front_match == 5:
        return "三等奖", front_match, back_match
    elif front_match == 4 and back_match == 2:
        return "四等奖", front_match, back_match
    elif front_match == 4 and back_match == 1:
        return "五等奖", front_match, back_match
    elif front_match == 3 and back_match == 2:
        return "六等奖", front_match, back_match
    elif (front_match == 4) or (front_match == 3 and back_match == 1):
        return "七等奖", front_match, back_match
    elif (front_match == 2 and back_match == 2) or (front_match == 3) \
            or (front_match == 1 and back_match == 2) or (front_match == 2 and back_match == 1) \
            or (back_match == 2):
        return "八等奖", front_match, back_match
    return "未中奖", front_match, back_match


@mcp.tool()
def update_lottery(lottery_type: str, start_date: str, end_date: str) -> dict:
    """
    更新彩票开奖数据到本地数据库
    
    Args:
        lottery_type: 彩票类型，可选 'double_ball'(双色球) 或 'super_lotto'(大乐透)
        start_date: 开始日期，格式 YYYY-MM-DD
        end_date: 结束日期，格式 YYYY-MM-DD
    
    Returns:
        更新结果，包含新增记录数和总记录数
    """
    if lottery_type not in LOTTERY_CONFIG:
        return {'success': False, 'message': '无效的彩票类型，请使用 double_ball 或 super_lotto'}
    
    config = LOTTERY_CONFIG[lottery_type]
    db_path = get_db_path(lottery_type)
    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date, "%Y-%m-%d")
    
    db = load_db(db_path)
    parse_func = parse_double_ball if lottery_type == 'double_ball' else parse_super_lotto
    new_count, page = 0, 1
    
    while page <= 5:
        records = fetch_lottery_data(config['lottery_id'], page_num=page)
        if not records:
            break
        for record in records:
            open_time = record.get('openTime', '')
            if not open_time:
                continue
            date_str = open_time.split(' ')[0]
            try:
                record_dt = datetime.strptime(date_str, "%Y-%m-%d")
            except:
                continue
            if record_dt < start_dt or record_dt > end_dt or date_str in db:
                continue
            parsed = parse_func(record)
            if parsed:
                db[date_str] = parsed
                new_count += 1
        page += 1
    
    save_db(db, db_path)
    return {
        'success': True,
        'lottery_name': config['name'],
        'new_count': new_count,
        'total_count': len(db),
        'message': f'{config["name"]}更新完成，新增{new_count}条，共{len(db)}条记录'
    }

@mcp.tool()
def query_lottery(lottery_type: str, start_date: str, end_date: str) -> dict:
    """
    查询指定日期范围内的开奖结果
    
    Args:
        lottery_type: 彩票类型，可选 'double_ball'(双色球) 或 'super_lotto'(大乐透)
        start_date: 开始日期，格式 YYYY-MM-DD
        end_date: 结束日期，格式 YYYY-MM-DD
    
    Returns:
        开奖结果列表
    """
    if lottery_type not in LOTTERY_CONFIG:
        return {'success': False, 'message': '无效的彩票类型'}
    
    config = LOTTERY_CONFIG[lottery_type]
    db_path = get_db_path(lottery_type)
    db = load_db(db_path)
    
    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date, "%Y-%m-%d")
    
    results = []
    for date_str, record in sorted(db.items(), reverse=True):
        try:
            record_dt = datetime.strptime(date_str, "%Y-%m-%d")
            if start_dt <= record_dt <= end_dt:
                results.append({'date': date_str, **record})
        except:
            continue
    
    return {
        'success': True,
        'lottery_type': lottery_type,
        'lottery_name': config['name'],
        'results': results,
        'count': len(results)
    }


@mcp.tool()
def check_prize(lottery_type: str, start_date: str, end_date: str, numbers: list[int]) -> dict:
    """
    检查指定号码在日期范围内的中奖情况
    
    Args:
        lottery_type: 彩票类型，可选 'double_ball'(双色球) 或 'super_lotto'(大乐透)
        start_date: 开始日期，格式 YYYY-MM-DD
        end_date: 结束日期，格式 YYYY-MM-DD
        numbers: 号码列表
            - 双色球: 7个数字，前6个为红球(1-33)，最后1个为蓝球(1-16)
            - 大乐透: 7个数字，前5个为前区(1-35)，后2个为后区(1-12)
    
    Returns:
        中奖结果，包含每期的匹配情况和中奖等级
    """
    if lottery_type not in LOTTERY_CONFIG:
        return {'success': False, 'message': '无效的彩票类型'}
    
    if lottery_type == 'double_ball':
        if len(numbers) != 7:
            return {'success': False, 'message': '双色球需要7个号码(6红+1蓝)'}
        my_red, my_blue = sorted(numbers[:6]), numbers[6]
    else:
        if len(numbers) != 7:
            return {'success': False, 'message': '大乐透需要7个号码(5前区+2后区)'}
        my_front, my_back = sorted(numbers[:5]), sorted(numbers[5:])
    
    config = LOTTERY_CONFIG[lottery_type]
    db_path = get_db_path(lottery_type)
    db = load_db(db_path)
    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date, "%Y-%m-%d")
    
    results = []
    for date_str, record in sorted(db.items(), reverse=True):
        try:
            record_dt = datetime.strptime(date_str, "%Y-%m-%d")
            if not (start_dt <= record_dt <= end_dt):
                continue
        except:
            continue
        
        if lottery_type == 'double_ball':
            prize, red_match, blue_match = check_double_ball_prize(
                my_red, my_blue, record['red'], record['blue'])
            results.append({
                'date': date_str, 'period': record['period'], 'prize': prize,
                'draw_red': record['red'], 'draw_blue': record['blue'],
                'red_match': red_match, 'blue_match': blue_match
            })
        else:
            prize, front_match, back_match = check_super_lotto_prize(
                my_front, my_back, record['front'], record['back'])
            results.append({
                'date': date_str, 'period': record['period'], 'prize': prize,
                'draw_front': record['front'], 'draw_back': record['back'],
                'front_match': front_match, 'back_match': back_match
            })
    
    win_results = [r for r in results if r['prize'] != '未中奖']
    return {
        'success': True,
        'lottery_type': lottery_type,
        'lottery_name': config['name'],
        'my_numbers': numbers,
        'results': results,
        'win_results': win_results,
        'win_count': len(win_results),
        'total_count': len(results)
    }

@mcp.tool()
def get_latest_results(lottery_type: str, count: int = 5) -> dict:
    """
    获取最近几期的开奖结果
    
    Args:
        lottery_type: 彩票类型，可选 'double_ball'(双色球) 或 'super_lotto'(大乐透)
        count: 获取的期数，默认5期
    
    Returns:
        最近几期的开奖结果
    """
    if lottery_type not in LOTTERY_CONFIG:
        return {'success': False, 'message': '无效的彩票类型'}
    
    config = LOTTERY_CONFIG[lottery_type]
    db_path = get_db_path(lottery_type)
    db = load_db(db_path)
    
    results = []
    for date_str, record in sorted(db.items(), reverse=True)[:count]:
        results.append({'date': date_str, **record})
    
    return {
        'success': True,
        'lottery_name': config['name'],
        'results': results,
        'count': len(results)
    }

if __name__ == "__main__":
    mcp.run()

def main():
    """Entry point for the MCP server"""
    mcp.run()
