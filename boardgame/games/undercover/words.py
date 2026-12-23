"""The words, in groups of things close enough to be mistaken for each other. A game draws a group and two words from it.

A line is a group; words are split by " / ". Neighbouring lines are about similar things: the weaker word aid mixes them
in (tools.py). A word stands in one group only.
"""

from __future__ import annotations

import random

ZH = """
牛奶 / 豆浆 / 酸奶 / 椰汁
可乐 / 雪碧 / 芬达
咖啡 / 奶茶 / 可可
红茶 / 绿茶 / 乌龙茶
饺子 / 馄饨 / 包子 / 汤圆
粽子 / 月饼 / 青团
火锅 / 麻辣烫 / 关东煮
面条 / 米粉 / 粉丝
米饭 / 稀饭 / 炒饭
汉堡 / 三明治 / 肉夹馍 / 热狗
披萨 / 馅饼 / 煎饼果子
薯条 / 薯片 / 爆米花
冰淇淋 / 刨冰 / 冰棍
蛋糕 / 面包 / 饼干
巧克力 / 棉花糖 / 口香糖
西瓜 / 哈密瓜 / 木瓜
橙子 / 柚子 / 柠檬
苹果 / 梨 / 桃子
草莓 / 樱桃 / 蓝莓 / 葡萄
土豆 / 红薯 / 芋头
黄瓜 / 丝瓜 / 苦瓜
白菜 / 生菜 / 菠菜
豆腐 / 豆干 / 腐竹
香菜 / 韭菜 / 大蒜
辣椒 / 花椒 / 芥末
酱油 / 醋 / 蚝油
烤鸭 / 炸鸡 / 烤鱼
口红 / 指甲油 / 眉笔
香水 / 花露水 / 空气清新剂
洗发水 / 沐浴露 / 洗洁精
牙刷 / 梳子 / 剃须刀
毛巾 / 纸巾 / 抹布
雨伞 / 雨衣 / 遮阳帽
眼镜 / 墨镜 / 望远镜
手表 / 闹钟 / 沙漏
戒指 / 手镯 / 项链 / 耳环
围巾 / 领带 / 披肩
手套 / 袜子 / 口罩
牛仔裤 / 运动裤 / 短裤
羽绒服 / 毛衣 / 风衣
高跟鞋 / 运动鞋 / 拖鞋 / 靴子
书包 / 行李箱 / 手提包
枕头 / 被子 / 床垫
沙发 / 躺椅 / 板凳
空调 / 电风扇 / 暖气
冰箱 / 微波炉 / 烤箱
洗衣机 / 烘干机 / 吸尘器
电视 / 投影仪 / 平板电脑
键盘 / 鼠标 / 手柄
耳机 / 音箱 / 麦克风
相机 / 摄像头 / 镜子
铅笔 / 钢笔 / 毛笔 / 粉笔
橡皮 / 修正带 / 胶水
日记 / 情书 / 检讨书
词典 / 百科全书 / 说明书
地铁 / 公交车 / 高铁
出租车 / 救护车 / 校车
飞机 / 直升机 / 热气球
自行车 / 摩托车 / 滑板车
轮船 / 潜水艇 / 帆船
电梯 / 楼梯 / 旋转门
医院 / 药店 / 养老院
图书馆 / 书店 / 自习室
超市 / 便利店 / 菜市场
电影院 / 剧院 / 演唱会
动物园 / 水族馆 / 植物园
游乐园 / 游泳池 / 海滩
宿舍 / 酒店 / 民宿
操场 / 体育馆 / 健身房
沙漠 / 草原 / 雪山
湖泊 / 河流 / 水库
瀑布 / 喷泉 / 温泉
太阳 / 月亮 / 流星
彩虹 / 极光 / 晚霞
下雪 / 下雨 / 冰雹
地震 / 海啸 / 台风
春节 / 元宵节 / 中秋节
圣诞节 / 万圣节 / 感恩节
生日 / 婚礼 / 毕业典礼
老虎 / 狮子 / 豹子
狼 / 狐狸 / 哈士奇
猫 / 兔子 / 仓鼠
熊猫 / 考拉 / 树懒
海豚 / 鲨鱼 / 鲸鱼
企鹅 / 北极熊 / 海豹
蝴蝶 / 蜻蜓 / 飞蛾
蚂蚁 / 蜜蜂 / 蜘蛛
青蛙 / 蜥蜴 / 乌龟
燕子 / 鸽子 / 乌鸦
玫瑰 / 牡丹 / 郁金香
荷花 / 水仙 / 菊花
仙人掌 / 芦荟 / 含羞草
竹子 / 甘蔗 / 芦苇
足球 / 篮球 / 排球
乒乓球 / 羽毛球 / 网球
象棋 / 围棋 / 五子棋
扑克 / 麻将 / 狼人杀
魔方 / 拼图 / 积木
滑雪 / 滑冰 / 冲浪
跑步 / 跳绳 / 爬山
瑜伽 / 太极拳 / 广场舞
钢琴 / 吉他 / 小提琴 / 古筝
魔术 / 杂技 / 木偶戏
相声 / 脱口秀 / 辩论赛
电视剧 / 动画片 / 纪录片
漫画 / 小说 / 杂志
考试 / 面试 / 体检
作业 / 论文 / 简历
老师 / 教练 / 导游
医生 / 护士 / 兽医
警察 / 保安 / 消防员
律师 / 法官 / 侦探
演员 / 歌手 / 主持人
程序员 / 黑客 / 科学家
快递员 / 外卖员 / 邮递员
理发师 / 化妆师 / 裁缝
孙悟空 / 哪吒 / 二郎神
猪八戒 / 沙僧 / 牛魔王
诸葛亮 / 曹操 / 关羽
李白 / 杜甫 / 苏轼
白雪公主 / 灰姑娘 / 睡美人
蜘蛛侠 / 蝙蝠侠 / 钢铁侠
奥特曼 / 变形金刚 / 高达
僵尸 / 吸血鬼 / 木乃伊
天使 / 精灵 / 美人鱼
机器人 / 外星人 / 克隆人
我的世界 / 泰拉瑞亚 / 乐高
原神 / 崩坏：星穹铁道 / 塞尔达传说
微信 / 短信 / 电子邮件
抖音 / 微博 / 小红书
红包 / 压岁钱 / 奖学金
彩票 / 股票 / 盲盒
身份证 / 护照 / 驾照
钥匙 / 密码 / 指纹
保险箱 / 存钱罐 / 钱包
初恋 / 暗恋 / 网恋
失眠 / 熬夜 / 赖床
做梦 / 幻想 / 回忆
打喷嚏 / 咳嗽 / 打嗝
感冒 / 过敏 / 晕车
搬家 / 旅游 / 出差
堵车 / 排队 / 迟到
自拍 / 证件照 / 全家福
鬼屋 / 密室逃脱 / 过山车
"""

EN = """
milk / yogurt / cream
coffee / tea / hot chocolate
cola / lemonade / iced tea
burger / sandwich / hot dog / taco
pizza / lasagna / garlic bread
fries / chips / popcorn
ice cream / milkshake / popsicle
cake / muffin / doughnut
pancake / waffle / crepe
noodles / spaghetti / ramen
orange / lemon / grapefruit
apple / pear / peach
strawberry / cherry / blueberry
potato / carrot / pumpkin
ketchup / mustard / hot sauce
toothbrush / comb / razor
shampoo / soap / toothpaste
towel / blanket / pillow
umbrella / raincoat / sunglasses
watch / alarm clock / hourglass
ring / necklace / bracelet
scarf / tie / mittens
sneakers / slippers / boots
backpack / suitcase / wallet
sofa / hammock / bench
fridge / microwave / dishwasher
keyboard / mouse / game controller
headphones / speaker / microphone
camera / mirror / binoculars
pencil / chalk / paintbrush
diary / love letter / postcard
subway / bus / train
airplane / helicopter / hot air balloon
bicycle / motorcycle / scooter
submarine / sailboat / canoe
elevator / escalator / staircase
hospital / pharmacy / dentist
library / bookstore / museum
cinema / theatre / concert
zoo / aquarium / circus
gym / swimming pool / playground
desert / beach / volcano
waterfall / fountain / hot spring
rainbow / northern lights / sunset
snow / hail / fog
earthquake / tsunami / tornado
Christmas / Halloween / Thanksgiving
birthday / wedding / graduation
tiger / lion / leopard
wolf / fox / husky
cat / rabbit / hamster
penguin / polar bear / seal
dolphin / shark / whale
butterfly / dragonfly / moth
bee / ant / spider
frog / lizard / turtle
rose / tulip / sunflower
soccer / basketball / volleyball
tennis / badminton / ping pong
chess / checkers / poker
puzzle / Rubik's cube / Lego
skiing / skating / surfing
piano / guitar / violin
magician / clown / acrobat
exam / job interview / driving test
teacher / coach / babysitter
doctor / nurse / vet
police officer / security guard / firefighter
actor / singer / comedian
Spider-Man / Batman / Iron Man
zombie / vampire / mummy
angel / elf / mermaid
robot / alien / ghost
Minecraft / Terraria / Roblox
password / key / fingerprint
lottery / stock market / casino
passport / driver's license / student card
insomnia / nightmare / jet lag
sneeze / cough / hiccup
moving house / road trip / camping
traffic jam / waiting in line / rush hour
selfie / passport photo / family portrait
haunted house / roller coaster / escape room
"""


def groups(language: str) -> list[list[str]]:
    return [line.split(" / ") for line in (EN if language == "en" else ZH).strip().splitlines()]


def draw(language: str, rng: random.Random) -> tuple[str, str]:
    a, b = rng.sample(rng.choice(groups(language)), 2)
    return a, b
