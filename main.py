import os
import time
import json
import numpy as np
import shutil
import requests
from tqdm import tqdm
from lxml import html
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from VPNGateManager.vpngate_manager import *

import yomitoku
from yomitoku import OCR
from yomitoku.data.functions import load_image
from yomitoku.constants import (
    MIN_IMAGE_SIZE,
    WARNING_IMAGE_SIZE,
)

import nest_asyncio
nest_asyncio.apply()

###
# warningが喧しいので消去
def validate_image(img: np.ndarray):
    h, w = img.shape[:2]
    if h < MIN_IMAGE_SIZE or w < MIN_IMAGE_SIZE:
        raise ValueError("Image size is too small.")

    if min(h, w) < WARNING_IMAGE_SIZE:
        # logger.warning(
        #     """
        #     The image size is small, which may result in reduced OCR accuracy. 
        #     The process will continue, but it is recommended to input images with a minimum size of 720 pixels on the shorter side.
        #     """
        # )
        pass
yomitoku.data.functions.validate_image = validate_image

def observer(cls, func):
    def wrapper(*args, **kwargs):
        try:
            start = time.time()
            result = func(*args, **kwargs)
            elapsed = time.time() - start
            # logger.info(f"{cls.__name__} {func.__name__} elapsed_time: {elapsed}")
        except Exception as e:
            # logger.error(f"Error occurred in {cls.__name__} {func.__name__}: {e}")
            raise e
        return result

    return wrapper
yomitoku.base.observer = observer
###

configs = {"text_detector": {"path_cfg": "text_detector.yaml"}}
analyzer = OCR(visualize = False, device = "cuda", configs = configs)

DATA_DIR = "bokete_data"
IMAGE_DIR = "bokete_image"

os.makedirs(DATA_DIR, exist_ok = True)
os.makedirs(IMAGE_DIR, exist_ok = True)
if len(os.listdir(DATA_DIR)) != 0:
    START_NUM = list(sorted([int(JP.split(".")[0]) for JP in os.listdir(DATA_DIR)]))[-1]
else:
    START_NUM = 1

def get_option():

    USER_AGENTS = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36 Edg/137.0.0.0",
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_6_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.6 Mobile/15E148 Safari/604.1",
    ]

    chrome_options = Options()
    chrome_options.add_argument(f"--user-agent={np.random.choice(USER_AGENTS)}")
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option("useAutomationExtension", False)
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")

    return chrome_options

driver = webdriver.Chrome(options=get_option())

verbose = False # True
def reset_vpn(test_url="https://bokete.jp"):
    @timeout(15)
    def func():
        if verbose: print("A")
        VpngateManager(verbose=verbose)
        if verbose: print("B")
        requests.get(test_url)
        if verbose: print("C")

    while True:
        try:
            func()
            break
        except TimeoutError:
            if verbose: print("タイムアウト発生, 再アクセス")

reset_vpn()
boke_number = START_NUM

with tqdm(total = None) as pb:
    while True:

        driver = webdriver.Chrome(options = get_option())
        URL = f"https://bokete.jp/odai/{boke_number}"
        pb.set_postfix({"URL" : URL})

        try:
            @timeout(10)
            def func():
                driver.get(URL)
            func()
        except:
            pb.set_postfix({"URL" : URL, "VPN": "接続待機"})
            reset_vpn(test_url = URL)
            continue
        
        full_html = driver.page_source
        # お題がない場合
        if "ページは見つかりませんでした" in full_html:
            pb.update(1)
            boke_number += 1    
            continue

        if "<title>ボケて アクセスが集中しています</title>" in full_html:
            pb.set_postfix({"URL" : URL, "VPN": "接続待機"})
            reset_vpn(test_url = URL)
            continue

        # ボタンが押せる限り読み込みボタンを押す
        current_num_container = 0
        continue_flag = False
        while True:
            try:
                # ボタンが画面にあるか確認する
                next_button = driver.find_element(By.XPATH, "//*[@id='__next']/main/div[2]/button")
            except:
                # ボタンが画面に無い場合
                break

            try:
                # ボタンを押せるか確認する
                driver.execute_script("arguments[0].click();", next_button)
            except:
                continue_flag = True
                break

            full_html = driver.page_source
            row_html = html.fromstring(full_html)
            containers = row_html.xpath('//div[@id="__next"]/main/div[2]/div[*]')

            # ボタンを押してもコンテナの数が変わらない場合
            if len(containers) == current_num_container: break
            current_num_container = len(containers)

            # クリック速度が早すぎるとボタンが押せないので待機
            time.sleep( 0.1 )

        # クリック中にアクセス拒否された場合
        if continue_flag:
            pb.set_postfix({"URL" : URL, "VPN": "接続待機"})
            reset_vpn(test_url = URL)
            continue
        
        full_html = driver.page_source
        row_html = html.fromstring(full_html)

        try:
            # ページに表示されるコンテナ数
            num_containers = int(row_html.xpath('//*[@id="__next"]/main/div[2]/div[1]/div[3]/div/a[1]/button/text()[2]')[0])
            # お題画像のURL
            image_link = "https:" + row_html.xpath('//*[@id="__next"]/main/div[2]/div[1]/a/figure/img/@src')[0]
            # コンテナ
            containers = row_html.xpath('//div[@id="__next"]/main/div[2]/div[*]')
        except:
            continue
        
        bokes = list()
        for i, C in enumerate( containers[1:] ):
            try:
                boke = C.xpath('./div/div/div/div[1]/a[2]/h1/text()')[0]
                star = C.xpath('./div/div/div/div[1]/div[3]/div[1]/a/text()')
                star = int("".join(star).replace(",", ""))
                date = C.xpath('./div/div/div/div[1]/div[3]/div[2]/a/text()')[0]

                bokes.append({
                    "boke" : boke,
                    "star" : star,
                    "date" : date
                })
            except:
                continue
        
        # お題に対してボケが1つも投稿されていない場合
        if len(bokes) == 0:
            pb.update(1)
            boke_number += 1
            continue

        # 画像の書き出し
        try:
            response = requests.get(image_link)
        except:
            pb.set_postfix({"URL" : URL, "VPN": "接続待機"})
            reset_vpn(test_url = URL)
            continue
        if response.status_code == 200:
            with open(f"{IMAGE_DIR}/{boke_number}.jpg", "wb") as f:
                f.write(response.content)
        elif response.status_code == 403:
            pb.update(1)
            boke_number += 1    
            continue
        
        # 画像のOCR
        try:
            image = load_image(f"{IMAGE_DIR}/{boke_number}.jpg")[0]
        except ValueError as e:
            # 画像サイズが小さいとOCRできないためスキップ
            print(f"{IMAGE_DIR}/{boke_number}.jpg")
            pb.update(1)
            boke_number += 1
            continue
        except Exception as e:
            print(e)
            raise

        results, _ = analyzer(image)
        results.to_json("tmp.json")
        with open("tmp.json", "r") as f:
            words = json.load(f)
        
        # ボケの書き出し
        with open(f"{DATA_DIR}/{boke_number}.json", "w",  encoding="utf-8") as f:
            json.dump({
                "image_link" : image_link,
                "bokes" : bokes,
                "words": words
            }, f, ensure_ascii=False)
        
        pb.update(1)
        boke_number += 1

        driver.quit()
        del driver