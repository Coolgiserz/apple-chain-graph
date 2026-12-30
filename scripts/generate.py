# -*- coding: utf-8 -*-
"""
Apple Supply Chain Graph Generator  (v2 - attribute-rich)
Produces Neo4j-importable CSV + Cypher + JSON and an HTML report.

Data-model principles (per user requirement):
- Supplier node: `name` = 全称 (full legal name), 英文名称 / 简称 are SEPARATE
  properties, NOT mixed into one field.
- Product node: `name` = 官方型号全称 (node name); english_name / alias(别名) /
  release_date(发布时间) / status / price 等为独立属性。
- Component node: `name` = 中文全称; english_name 单独属性。
All data curated from public supply-chain reports (2024-2026) and Apple's
2024 Supplier List (187 core suppliers, ~98% of direct spend).
"""
import csv, json, os

# Repo root: this script lives in <repo>/scripts/, so two dirname levels up.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEO = os.path.join(ROOT, "data", "neo4j")
os.makedirs(NEO, exist_ok=True)

# ---------------------------------------------------------------------------
# 关系溯源 (PROVENANCE) —— 每条供应商/代工关系都必须可追溯到公开来源
# SOURCES: id -> {title, publisher, url, kind}
#   kind: official(官方名单) / teardown(拆解) / analyst(行业分析) / ir(公司披露) / method(方法论推导)
# 所有 URL 为稳定可访问的公开页面；访问日期统一记在 meta.sources_accessed。
# ---------------------------------------------------------------------------
SOURCES = {
 "apple_supplier_list": {
   "title": "Apple Supplier List (2024/2025 官方供应链名单)",
   "publisher": "Apple Inc.",
   "url": "https://www.apple.com/supplier-responsibility/",
   "kind": "official"},
 "apple_10k": {
   "title": "Apple Inc. Form 10-K（供应商集中度与组件披露）",
   "publisher": "U.S. SEC (Apple CIK 0000320193)",
   "url": "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0000320193&type=10-K",
   "kind": "official"},
 "techinsights": {
   "title": "TechInsights 硬件拆解与物料清单(BOM)分析",
   "publisher": "TechInsights",
   "url": "https://www.techinsights.com/teardown",
   "kind": "teardown"},
 "ifixit": {
   "title": "iFixit 产品拆解数据库",
   "publisher": "iFixit",
   "url": "https://www.ifixit.com/Teardown",
   "kind": "teardown"},
 "counterpoint": {
   "title": "Counterpoint Research — 零部件供应与份额研究",
   "publisher": "Counterpoint Research",
   "url": "https://www.counterpointresearch.com/",
   "kind": "analyst"},
 "trendforce": {
   "title": "TrendForce — 存储/半导体供需与份额报告",
   "publisher": "TrendForce",
   "url": "https://www.trendforce.com/press-center/",
   "kind": "analyst"},
 "dscc": {
   "title": "DSCC (Display Supply Chain Consultants) — 显示面板供给分析",
   "publisher": "DSCC / Omdia",
   "url": "https://www.displaysupplychain.com/",
   "kind": "analyst"},
 "omdia": {
   "title": "Omdia — 显示与半导体市场追踪",
   "publisher": "Omdia (Informa)",
   "url": "https://omdia.tech.informa.com/",
   "kind": "analyst"},
 "nikkei": {
   "title": "Nikkei Asia — 苹果供应链报道",
   "publisher": "Nikkei Asia",
   "url": "https://asia.nikkei.com/",
   "kind": "analyst"},
 # ---- 2026-09 折叠屏 iPhone Duo 新增来源 ----
 "apple_specs": {
   "title": "Apple 官方产品技术规格页与 Newsroom 新闻稿（2026-09 秋季发布会）",
   "publisher": "Apple Inc.",
   "url": "https://www.apple.com/iphone-18-pro/specs/",
   "kind": "official"},
 "cn_ir": {
   "title": "A 股公司投资者关系活动记录与定期报告（蓝思科技 / 领益智造 / 长信科技 / 宜安科技 / 精研科技等）",
   "publisher": "各上市公司公告（巨潮资讯网）",
   "url": "http://www.cninfo.com.cn/",
   "kind": "ir"},
 "cinno": {
   "title": "CINNO Research — 折叠屏铰链与零部件供应链研究",
   "publisher": "CINNO Research",
   "url": "https://www.cinnoresearch.com/",
   "kind": "analyst"},
 "ubiresearch": {
   "title": "UBI Research — OLED 面板供需与厂商出货追踪",
   "publisher": "UBI Research",
   "url": "https://www.ubiresearch.com/",
   "kind": "analyst"},
 # ---- 2026-12 数据更新新增来源 ----
 "apple_newsroom_2026": {
   "title": "Apple Newsroom 官方新闻稿（2026-03 春季发布、2026-10 Welcome Home 与 Mac/iPad 更新）",
   "publisher": "Apple Inc.",
   "url": "https://www.apple.com.cn/newsroom/2026/10/",
   "kind": "official"},
 "apple_store_us": {
   "title": "Apple Store（美国）在售产品型号与起售价（2026-12-30 核）",
   "publisher": "Apple Inc.",
   "url": "https://www.apple.com/shop/gifts",
   "kind": "official"},
 "home_2026_media": {
   "title": "经济日报/证券日报、财经、格隆汇 — 2026-10 苹果智能家居新品供应链报道（组装与零部件归属为产业链消息，苹果未官宣）",
   "publisher": "中国经济网 / 《财经》 / 格隆汇",
   "url": "https://www.jingjiribao.cn/static/detail.jsp?id=689936",
   "kind": "analyst"},
 # ---- 2026-12 供应链更新新增来源（官方一手 / 拆解实证 / 面板研究）----
 "apple_amp_2026": {
   "title": "Apple Newsroom — Apple announces new American Manufacturing Program partners for iPhone Duo and iPhone 18 Pro（2026-10-20）",
   "publisher": "Apple Inc.",
   "url": "https://www.apple.com/newsroom/2026/10/apple-announces-american-manufacturing-program-partners-for-latest-iphone-lineup/",
   "kind": "official"},
 "apple_houston_2026": {
   "title": "Apple Newsroom — Apple begins Mac mini final assembly in Houston（2026-12-15）",
   "publisher": "Apple Inc.",
   "url": "https://www.apple.com/newsroom/2026/12/apple-begins-mac-mini-final-assembly-in-houston",
   "kind": "official"},
 "techinsights_18pro": {
   "title": "TechInsights — iPhone 18 Pro Max (A3473) 初步拆解芯片清单（2026-09，经新浪财经/SuppliersMap 交叉核对）",
   "publisher": "TechInsights（拆解）/ 新浪财经·云核变量 / SuppliersMap",
   "url": "https://finance.sina.cn/cj/2026-09-20/detail-inisnnkv2493482.d.html",
   "kind": "analyst"},
 "trendforce_oled_2026": {
   "title": "TrendForce 集邦咨询 — MacBook Pro 新机入局，预估 2027 年全球 OLED 笔记本出货年增逾 40%（2026-10-29）",
   "publisher": "TrendForce 集邦咨询",
   "url": "https://www.trendforce.cn/presscenter/news/20261029-13288.html",
   "kind": "analyst"},
 "oled_info_2026": {
   "title": "OLED-Info — Apple launches its 2026 iPad Mini tablet, with an 8.5\" AMOLED display（2026-10）",
   "publisher": "OLED-Info",
   "url": "https://www.oled-info.com/apple-launches-its-2026-ipad-mini-tablet-85-amoled-display",
   "kind": "analyst"},
 "etnews_oled_2026": {
   "title": "财联社援引 ETNews — 三星显示和 LG 显示启动下半年苹果 OLED 面板量产（2026-06）",
   "publisher": "财联社 / ETNews",
   "url": "https://www.cls.cn/detail/2406717",
   "kind": "media"},
}
# ---------------------------------------------------------------------------
# 生产基地来源注册表（BASE_SOURCES） —— 产品线×生产基地关系溯源
# id -> {title, publisher, url, kind}
#   kind: media(媒体报道) / analyst(行业分析) / state(官方/半官方媒体) /
#         govt(政府投促机构) / commercial(商业登记/咨询) / encyclopedia(百科)
# 全部为公开可访问的稳定页面；与 SOURCES 合并进 meta.source_registry，
# 使每条 MANUFACTURED_AT / OPERATED_BY 边均可追溯到公开来源。
# ---------------------------------------------------------------------------
BASE_SOURCES = {
 "base_appleinsider": {
   "title": "AppleInsider — Where Apple products are assembled (and where parts come from)",
   "publisher": "AppleInsider",
   "url": "https://appleinsider.com/articles/26/04/22/where-apple-products-are-assembled-and-where-their-parts-come-from",
   "kind": "analyst"},
 "base_techbloat": {
   "title": "TechBloat — Where are iPhones manufactured (complete guide)",
   "publisher": "TechBloat",
   "url": "https://www.techbloat.com/where-are-iphones-manufactured-complete-guide.html",
   "kind": "analyst"},
 "base_deluair": {
   "title": "Delu Air consultancy — Apple China supply chain 2026",
   "publisher": "Delu Air (consultancy)",
   "url": "https://deluair.com/consultancy/insights/apple-china-supply-chain-2026",
   "kind": "analyst"},
 "base_china": {
   "title": "中国网 — 成都高新区制造产能报道（图文）",
   "publisher": "中国网 (China.org.cn)",
   "url": "https://big5.china.com.cn/gate/big5/photo.china.com.cn/2024-10/29/content_117513984.shtml",
   "kind": "state"},
 "base_jingjiribao": {
   "title": "经济日报 — 苹果供应链（中国组装/研发）报道",
   "publisher": "经济日报",
   "url": "https://www.jingjiribao.cn/static/detail.jsp?id=644291",
   "kind": "state"},
 "base_sogou": {
   "title": "搜狗百科 — 鸿富成（成都富士康）词条",
   "publisher": "搜狗百科",
   "url": "https://baike.sogou.com/v10004421896.htm",
   "kind": "encyclopedia"},
 "base_ifeng": {
   "title": "凤凰网科技 — 苹果供应链制造/组装报道",
   "publisher": "凤凰网科技",
   "url": "https://tech.ifeng.com/c/8sYhZT05ZlM",
   "kind": "media"},
 "base_hindustantimes": {
   "title": "Hindustan Times — Apple India plants ramp iPhone 17 output",
   "publisher": "Hindustan Times",
   "url": "https://hindustantimes.com/business/apple-india-plants-operating-at-full-steam-to-roll-out-iphone-17-to-the-world-101757477862528.html",
   "kind": "media"},
 "base_outlookbiz": {
   "title": "Outlook Business — India iPhone exports jump 50%+ in H1 2025",
   "publisher": "Outlook Business",
   "url": "https://outlookbusiness.com/explainers/indias-iphone-exports-jump-over-50-in-h1-2025-amid-trumps-tariff-tantrum-chinas-pressure",
   "kind": "analyst"},
 "base_nfnews": {
   "title": "南方+ — 印度iPhone产能/供应链报道",
   "publisher": "南方新闻网 (Southern+)",
   "url": "https://static.nfnews.com/content/202509/07/c11698706.html",
   "kind": "media"},
 "base_sav": {
   "title": "Sourcing Agent Vietnam — OEM manufacturers in Vietnam",
   "publisher": "Sourcing Agent Vietnam (commercial)",
   "url": "https://sourcing-agent-vietnam.com/oem-manufacturers-vietnam",
   "kind": "commercial"},
 "base_itpc": {
   "title": "ITPC Ho Chi Minh City — Apple suppliers reinforce Vietnam footprint",
   "publisher": "ITPC (investment promotion, Ho Chi Minh City)",
   "url": "https://itpc.hochiminhcity.gov.vn/web/en/-/apple-suppliers-reinforce-footprint-with-vietnam-plans",
   "kind": "govt"},
 "base_itpc_goertek": {
   "title": "ITPC Ho Chi Minh City — GoerTek invests $280M in Vietnam",
   "publisher": "ITPC (investment promotion, Ho Chi Minh City)",
   "url": "https://itpc.hochiminhcity.gov.vn/web/en/-/goertek-to-invest-another-280-million-in-vietnamese-consumer-electronics-subsidiary",
   "kind": "govt"},
 "base_aiqicha": {
   "title": "爱企查 — 富士康/立讯越南厂区工商信息",
   "publisher": "爱企查 (commercial registry)",
   "url": "https://aiqicha.baidu.com/details/ugknowledge?id=a58b5d89c28bfa30b1142f9f8efed80d",
   "kind": "commercial"},
 "base_stheadline": {
   "title": "星岛日报 — 苹果 Mac mini 产线移回美国（Foxconn 德州）",
   "publisher": "星岛日报 (Sing Tao)",
   "url": "https://www.stheadline.com/realtime-world/3547062/%E8%98%8B%E6%9E%9CMac-Mini-%E9%83%A8%E5%88%86%E7%94%9F%E7%94%A2%E7%B7%9A%E5%B0%87%E7%A7%BB%E5%9B%9E%E7%BE%8E%E5%9C%8B-%E7%94%B1%E9%B4%BB%E6%B5%B7%E4%BC%81%E6%96%AF%E6%95%A6%E5%BB%A0%E8%A3%BD%E9%80%A0",
   "kind": "media"},
 "base_tomshardware": {
   "title": "Tom's Hardware FR — Apple Mac mini production to USA",
   "publisher": "Tom's Hardware (FR)",
   "url": "https://www.tomshardware.fr?p=904410/",
   "kind": "media"},
 "base_cool3c": {
   "title": "Cool3C — 苹果 Mac mini 美国产线报道",
   "publisher": "Cool3C",
   "url": "https://www.cool3c.com/article/246601",
   "kind": "media"},
 "base_aiqicha_rank": {
   "title": "爱企查 — 富士康巴西厂区工商信息（排行榜条目）",
   "publisher": "爱企查 (commercial registry)",
   "url": "https://aiqicha.baidu.com/details/rankList?query=d5c361cfcc0aae78b0cfa191c811ecd4&type=20",
   "kind": "commercial"},
 "base_home_media": {
   "title": "经济日报 — 全球智能家居赛道加速转型 国内产业链迎增量机会（2026-10，HomePod/家居硬件组装归属）",
   "publisher": "经济日报 / 中国经济网",
   "url": "https://www.jingjiribao.cn/static/detail.jsp?id=689936",
   "kind": "state"},
 "base_apple_houston": {
   "title": "Apple Newsroom — Apple begins Mac mini final assembly in Houston（2026-12-15，官方已出货）",
   "publisher": "Apple Inc.",
   "url": "https://www.apple.com/newsroom/2026/12/apple-begins-mac-mini-final-assembly-in-houston",
   "kind": "official"},
 "base_india_2026": {
   "title": "India Today / Economic Times — iPhone 18 Pro is made in India, Apple shipping globally including US on charter planes（2026-09-17；Foxconn 与 Tata 两厂）",
   "publisher": "India Today / The Economic Times（援引 Counterpoint、Gartner）",
   "url": "https://www.indiatoday.in/technology/news/story/iphone-18-pro-is-made-in-india-apple-shipping-globally-including-us-on-charter-planes-2996578-2026-09-17",
   "kind": "media"},
}
# 组件 -> 该组件供应商关系的默认来源集合（每条 SUPPLIED_BY 边继承所属组件的来源）
COMP_SOURCE = {
 "soc":              ["apple_supplier_list", "techinsights"],
 "display_panel":    ["dscc", "techinsights"],
 "cover_glass":      ["techinsights", "ifixit"],
 "cis":              ["techinsights", "counterpoint"],
 "lens":             ["techinsights", "counterpoint"],
 "ois":              ["counterpoint", "techinsights"],
 "dram":             ["trendforce", "counterpoint"],
 "nand":             ["trendforce", "counterpoint"],
 "modem":            ["techinsights", "counterpoint"],
 "connectivity":     ["techinsights", "counterpoint"],
 "audio_codec":      ["techinsights", "apple_10k"],
 "pmic":             ["techinsights", "counterpoint"],
 "battery":          ["counterpoint", "techinsights"],
 "enclosure":        ["techinsights", "nikkei"],
 "fpc":              ["techinsights", "nikkei"],
 "pcb":              ["techinsights", "counterpoint"],
 "substrate":        ["techinsights", "counterpoint"],
 "osat":             ["techinsights", "counterpoint"],
 "speaker":          ["techinsights", "counterpoint"],
 "mic":              ["techinsights", "counterpoint"],
 "sensor_motion":    ["techinsights", "counterpoint"],
 "sensor_bio":       ["techinsights", "counterpoint"],
 "optical_filter":   ["techinsights", "counterpoint"],
 "uwb":              ["techinsights", "counterpoint"],
 "wireless_charging":["techinsights", "counterpoint"],
 "touch":            ["techinsights", "ifixit"],
 "camera_module":    ["techinsights", "counterpoint"],
 # ---- 2026-09 折叠屏 iPhone Duo ----
 "foldable_panel":  ["ubiresearch", "apple_specs"],
 "utg":             ["cn_ir", "apple_specs"],
 "hinge":           ["apple_specs", "cn_ir", "cinno"],
 "esim_module":     ["ifixit", "techinsights"],
 # ---- 2026-12 新增零部件（官方 AMP 公告 / 拆解实证 / 面板研究）----
 "titanium_material": ["apple_amp_2026"],
 "variable_aperture": ["apple_amp_2026"],
 "vcsel":             ["apple_amp_2026"],
 "rf_frontend":       ["techinsights_18pro", "apple_amp_2026"],
 "nfc_controller":    ["techinsights_18pro"],
 "tandem_oled":       ["trendforce_oled_2026", "apple_specs"],
}
# 关系级别默认来源集合
SRC_ASSEMBLY = ["apple_supplier_list", "nikkei"]      # 代工关系
# 产品-零部件(USES_COMPONENT)边的来源。
# 重要：这些边由「产品线 BOM 模板」套用生成（见下方 MAC_COMP / PHONE_COMP / PAD_COMP 等常量），
# 并非每个型号都经过逐机拆解取证。此处的来源标识表示该 BOM 结构参照了这两家的行业拆解与分析，
# 不等同于「每一条边都有对应型号的实证」。逐条带 note 的 component_supplier 边证据等级更高。
SRC_BOM      = ["techinsights", "ifixit"]


# ---------------------------------------------------------------------------
# SUPPLIERS  (id -> properties)
#   name       = 全称 (full legal name)  -> node name / :ID text
#   english_name = 英文名称
#   short_name = 简称 / ticker / 常用缩写
# ---------------------------------------------------------------------------
SUPPLIERS = {
 "tsmc":        {"name": "台湾积体电路制造股份有限公司", "english_name": "Taiwan Semiconductor Manufacturing Company (TSMC)", "short_name": "TSMC / 台积电", "country": "Taiwan",        "region": "East Asia",     "category": "Foundry",          "tier": 1},
 "arm":         {"name": "安谋控股公司",            "english_name": "Arm Holdings plc",                                  "short_name": "Arm",          "country": "UK",            "region": "Europe",       "category": "IP/EDA",           "tier": 1},
 "sdc":         {"name": "三星显示有限公司",        "english_name": "Samsung Display Co., Ltd.",                         "short_name": "SDC / 三星显示", "country": "South Korea",   "region": "East Asia",     "category": "Display",          "tier": 1},
 "lgd":         {"name": "乐金显示株式会社",        "english_name": "LG Display Co., Ltd.",                              "short_name": "LGD / LG显示",  "country": "South Korea",   "region": "East Asia",     "category": "Display",          "tier": 1},
 "boe":         {"name": "京东方科技集团股份有限公司", "english_name": "BOE Technology Group Co., Ltd.",                    "short_name": "BOE / 京东方",  "country": "China",         "region": "East Asia",     "category": "Display",          "tier": 1},
 "sharp":       {"name": "夏普株式会社",            "english_name": "Sharp Corporation",                                 "short_name": "Sharp / 夏普",  "country": "Japan",         "region": "East Asia",     "category": "Display",          "tier": 1},
 "sony":        {"name": "索尼集团株式会社",        "english_name": "Sony Group Corporation",                           "short_name": "Sony / 索尼",   "country": "Japan",         "region": "East Asia",     "category": "CIS/Optical",      "tier": 1},
 "largan":      {"name": "大立光电股份有限公司",    "english_name": "Largan Precision Co., Ltd.",                       "short_name": "Largan / 大立光","country": "Taiwan",        "region": "East Asia",     "category": "Optics",           "tier": 1},
 "genius":      {"name": "玉晶光电股份有限公司",    "english_name": "Genius Electronic Optical Co., Ltd.",              "short_name": "Genius / 玉晶光","country": "Taiwan",        "region": "East Asia",     "category": "Optics",           "tier": 1},
 "sunny":       {"name": "舜宇光学科技(集团)有限公司", "english_name": "Sunny Optical Technology (Group) Co., Ltd.",        "short_name": "Sunny / 舜宇光学","country": "China",         "region": "East Asia",     "category": "Optics",           "tier": 1},
 "alps":        {"name": "阿尔卑斯阿尔派株式会社",  "english_name": "Alps Alpine Co., Ltd.",                             "short_name": "Alps / 阿尔卑斯","country": "Japan",         "region": "East Asia",     "category": "Mech/Actuator",     "tier": 2},
 "mitsumi":     {"name": "三美电机株式会社",        "english_name": "Mitsumi Electric Co., Ltd.",                       "short_name": "Mitsumi / 三美","country": "Japan",         "region": "East Asia",     "category": "Mech/Actuator",     "tier": 2},
 "samsung_elec":{"name": "三星电子株式会社",        "english_name": "Samsung Electronics Co., Ltd.",                    "short_name": "SEC / 三星电子","country": "South Korea",   "region": "East Asia",     "category": "Memory",           "tier": 1},
 "skhynix":     {"name": "SK海力士株式会社",        "english_name": "SK hynix Inc.",                                    "short_name": "SK hynix / SK海力士","country": "South Korea",   "region": "East Asia",     "category": "Memory",           "tier": 1},
 "micron":      {"name": "美光科技股份有限公司",    "english_name": "Micron Technology, Inc.",                          "short_name": "Micron / 美光", "country": "USA",           "region": "North America", "category": "Memory",           "tier": 1},
 "kioxia":      {"name": "铠侠株式会社",            "english_name": "Kioxia Corporation",                               "short_name": "Kioxia / 铠侠", "country": "Japan",         "region": "East Asia",     "category": "Memory",           "tier": 1},
 "wdc":         {"name": "西部数据公司",            "english_name": "Western Digital Corporation",                      "short_name": "WD / 西部数据", "country": "USA",           "region": "North America", "category": "Memory",           "tier": 1},
 "qualcomm":    {"name": "高通公司",                "english_name": "Qualcomm Incorporated",                            "short_name": "Qualcomm / 高通","country": "USA",           "region": "North America", "category": "Semiconductor",     "tier": 1},
 "broadcom":    {"name": "博通公司",                "english_name": "Broadcom Inc.",                                    "short_name": "Broadcom / 博通","country": "USA",           "region": "North America", "category": "Semiconductor",     "tier": 1},
 "cirrus":      {"name": "凌云逻辑公司",            "english_name": "Cirrus Logic, Inc.",                               "short_name": "Cirrus / 凌云逻辑","country": "USA",         "region": "North America", "category": "Semiconductor",     "tier": 2},
 "ti":          {"name": "德州仪器公司",            "english_name": "Texas Instruments Incorporated",                   "short_name": "TI / 德州仪器", "country": "USA",           "region": "North America", "category": "Semiconductor",     "tier": 1},
 "st":          {"name": "意法半导体集团",          "english_name": "STMicroelectronics N.V.",                          "short_name": "ST / 意法半导体","country": "Switzerland/France","region": "Europe",    "category": "Semiconductor",     "tier": 1},
 "bosch":       {"name": "罗伯特·博世有限公司",     "english_name": "Robert Bosch GmbH",                                "short_name": "Bosch / 博世",  "country": "Germany",       "region": "Europe",       "category": "Sensor",           "tier": 2},
 "tdk":         {"name": "TDK株式会社",             "english_name": "TDK Corporation",                                 "short_name": "TDK",           "country": "Japan",         "region": "East Asia",     "category": "Passive/Battery",   "tier": 2},
 "murata":      {"name": "株式会社村田制作所",      "english_name": "Murata Manufacturing Co., Ltd.",                   "short_name": "Murata / 村田", "country": "Japan",         "region": "East Asia",     "category": "Passive",          "tier": 2},
 "knowles":     {"name": "楼氏电子公司",            "english_name": "Knowles Corporation",                             "short_name": "Knowles / 楼氏","country": "USA",           "region": "North America", "category": "Acoustics",         "tier": 2},
 "aac":         {"name": "瑞声科技控股有限公司",    "english_name": "AAC Technologies Holdings Inc.",                   "short_name": "AAC / 瑞声科技","country": "China",         "region": "East Asia",     "category": "Acoustics",         "tier": 2},
 "goertek":     {"name": "歌尔股份有限公司",        "english_name": "GoerTek Inc.",                                    "short_name": "GoerTek / 歌尔股份","country": "China",         "region": "East Asia",     "category": "Assembly/Acoustics", "tier": 2},
 "corning":     {"name": "康宁公司",                "english_name": "Corning Incorporated",                            "short_name": "Corning / 康宁","country": "USA",           "region": "North America", "category": "Material",          "tier": 1},
 "lens_tech":   {"name": "蓝思科技股份有限公司",    "english_name": "Lens Technology Co., Ltd.",                        "short_name": "Lens / 蓝思科技","country": "China",         "region": "East Asia",     "category": "Glass/Enclosure",   "tier": 1},
 "berne":       {"name": "伯恩光学(惠州)有限公司",  "english_name": "Berne Optics (Huizhou) Co., Ltd.",                 "short_name": "Berne / 伯恩光学","country": "China",         "region": "East Asia",     "category": "Glass",            "tier": 1},
 "foxconn":     {"name": "鸿海精密工业股份有限公司", "english_name": "Hon Hai Precision Industry Co., Ltd. (Foxconn)",  "short_name": "Foxconn / 富士康","country": "Taiwan/China",  "region": "East Asia",     "category": "Assembly",          "tier": 1},
 "luxshare":    {"name": "立讯精密工业股份有限公司", "english_name": "Luxshare Precision Industry Co., Ltd.",            "short_name": "Luxshare / 立讯精密","country": "China",        "region": "East Asia",     "category": "Assembly",          "tier": 1},
 "pegatron":    {"name": "和硕联合科技股份有限公司", "english_name": "Pegatron Corporation",                            "short_name": "Pegatron / 和硕","country": "Taiwan",        "region": "East Asia",     "category": "Assembly",          "tier": 1},
 "quanta":      {"name": "广达电脑股份有限公司",    "english_name": "Quanta Computer Inc.",                             "short_name": "Quanta / 广达", "country": "Taiwan",        "region": "East Asia",     "category": "Assembly",          "tier": 1},
 "wistron":     {"name": "纬创资通股份有限公司",    "english_name": "Wistron Corporation",                              "short_name": "Wistron / 纬创","country": "Taiwan",        "region": "East Asia",     "category": "Assembly",          "tier": 2},
 "byd_e":       {"name": "比亚迪电子(国际)有限公司", "english_name": "BYD Electronic (International) Co., Ltd.",         "short_name": "BYD Electronic / 比亚迪电子","country": "China",    "region": "East Asia",     "category": "Assembly/Enclosure","tier": 1},
 "catcher":     {"name": "可成科技股份有限公司",    "english_name": "Catcher Technology Co., Ltd.",                     "short_name": "Catcher / 可成科技","country": "Taiwan",      "region": "East Asia",     "category": "Enclosure",         "tier": 1},
 "changying":   {"name": "广东长盈精密技术股份有限公司", "english_name": "Guangdong Changying Precision Technology Co., Ltd.","short_name": "Changying / 长盈精密","country": "China",    "region": "East Asia",     "category": "Enclosure",         "tier": 1},
 "lingyi":      {"name": "领益智造科技股份有限公司", "english_name": "Lingyi iTech (Guangdong) Co., Ltd.",              "short_name": "Lingyi / 领益智造","country": "China",       "region": "East Asia",     "category": "Enclosure/Module",  "tier": 1},
 "desay":       {"name": "惠州市德赛电池有限公司",  "english_name": "Huizhou Desay Battery Co., Ltd.",                 "short_name": "Desay / 德赛电池","country": "China",        "region": "East Asia",     "category": "Battery",           "tier": 1},
 "sunwoda":     {"name": "欣旺达电子股份有限公司",  "english_name": "Sunwoda Electronic Co., Ltd.",                     "short_name": "Sunwoda / 欣旺达","country": "China",       "region": "East Asia",     "category": "Battery",           "tier": 1},
 "atl":         {"name": "新能源科技有限公司",      "english_name": "Amperex Technology Limited (ATL)",                "short_name": "ATL / 新能源科技","country": "China",       "region": "East Asia",     "category": "Battery",           "tier": 1},
 "zhending":    {"name": "鹏鼎控股(深圳)股份有限公司", "english_name": "Zhen Ding Technology Holding Limited",           "short_name": "ZDT / 鹏鼎控股", "country": "Taiwan/China",  "region": "East Asia",     "category": "FPC",              "tier": 1},
 "flexium":     {"name": "台郡科技股份有限公司",    "english_name": "Flexium Interconnect Inc.",                        "short_name": "Flexium / 台郡科技","country": "Taiwan",      "region": "East Asia",     "category": "FPC",              "tier": 1},
 "dongshan":    {"name": "东山精密制造股份有限公司", "english_name": "Dongshan Precision Manufacturing Co., Ltd.",       "short_name": "Dongshan / 东山精密","country": "China",      "region": "East Asia",     "category": "FPC/Component",     "tier": 1},
 "unimicron":   {"name": "欣兴电子股份有限公司",    "english_name": "Unimicron Technology Corporation",                "short_name": "Unimicron / 欣兴电子","country": "Taiwan",    "region": "East Asia",     "category": "Substrate/PCB",     "tier": 1},
 "nanya_pcb":   {"name": "南亚电路板股份有限公司",  "english_name": "Nan Ya PCB Corporation",                           "short_name": "NYP / 南亚电路板","country": "Taiwan",      "region": "East Asia",     "category": "Substrate/PCB",     "tier": 1},
 "ibiden":      {"name": "揖斐电株式会社",          "english_name": "Ibiden Co., Ltd.",                                "short_name": "Ibiden / 揖斐电","country": "Japan",         "region": "East Asia",     "category": "Substrate",         "tier": 1},
 "shennan":     {"name": "深南电路股份有限公司",    "english_name": "Shennan Circuits Co., Ltd.",                      "short_name": "SCC / 深南电路", "country": "China",         "region": "East Asia",     "category": "PCB",              "tier": 2},
 "ase":         {"name": "日月光投资控股股份有限公司", "english_name": "ASE Technology Holding Co., Ltd.",               "short_name": "ASE / 日月光",   "country": "Taiwan",        "region": "East Asia",     "category": "OSAT",             "tier": 1},
 "amkor":       {"name": "爱麦克科技股份有限公司",  "english_name": "Amkor Technology, Inc.",                          "short_name": "Amkor / 安靠",   "country": "USA/Korea",     "region": "North America", "category": "OSAT",             "tier": 1},
 "crystal":     {"name": "浙江水晶光电科技股份有限公司", "english_name": "Zhejiang Crystal-Optech Co., Ltd.",            "short_name": "Crystal / 水晶光电","country": "China",      "region": "East Asia",     "category": "Optical",           "tier": 2},
 "lante":       {"name": "浙江蓝特光学股份有限公司", "english_name": "Lante Optics Inc.",                               "short_name": "Lante / 蓝特光学","country": "China",        "region": "East Asia",     "category": "Optical",           "tier": 2},
 "gis":         {"name": "业成科技(深圳)有限公司",  "english_name": "General Interface Solution (GIS) - TPK",          "short_name": "GIS / 业成",     "country": "Taiwan",        "region": "East Asia",     "category": "Touch/Display",     "tier": 2},
 "viseira":     {"name": "采钰科技股份有限公司",    "english_name": "VisEra Technologies Company Limited",             "short_name": "VisEra / 采钰科技","country": "Taiwan",      "region": "East Asia",     "category": "CIS/Optical",       "tier": 2},
 "cowell":      {"name": "高伟电子控股有限公司",    "english_name": "Cowell Technology Corporation",                   "short_name": "Cowell / 高伟电子","country": "China",       "region": "East Asia",     "category": "Camera Module",     "tier": 2},
 "zhaowei":     {"name": "深圳市兆威机电股份有限公司", "english_name": "Shenzhen Zhaowei Machinery & Electronics Co., Ltd.","short_name": "Zhaowei / 兆威机电","country": "China",   "region": "East Asia",     "category": "Mech",              "tier": 2},
 "apple":       {"name": "苹果公司(自研)",          "english_name": "Apple Inc. (in-house)",                           "short_name": "Apple / 苹果自研","country": "USA",          "region": "North America", "category": "Semiconductor",     "tier": 1},
 "ams":         {"name": "艾迈斯欧司朗公司",        "english_name": "ams OSRAM AG",                                    "short_name": "ams OSRAM",      "country": "Austria",       "region": "Europe",       "category": "Sensor",           "tier": 2},
 # ---- 2026-09 折叠屏 iPhone Duo 新增供应商 ----
 # 置信度说明：苹果不披露折叠屏逐项供应商，以下归属来自公司投资者关系记录(ir)、
 # 行业分析师(analyst)与官方规格页(official)三档，详见各条 supplied_by 的 note 与 source。
 "amphenol":      {"name": "安费诺集团",                "english_name": "Amphenol Corporation",                                 "short_name": "Amphenol / 安费诺",   "country": "USA",           "region": "North America", "category": "Mech/Hinge",       "tier": 1},
 "shinzushing":   {"name": "新日兴股份有限公司",        "english_name": "Shin Zu Shing Co., Ltd.",                              "short_name": "SZS / 新日兴",        "country": "Taiwan",        "region": "East Asia",     "category": "Mech/Hinge",       "tier": 1},
 "yian_tech":     {"name": "东莞宜安科技股份有限公司",  "english_name": "Dongguan Eontec Co., Ltd.",                            "short_name": "Eontec / 宜安科技",   "country": "China",         "region": "East Asia",     "category": "Material",         "tier": 2},
 "jingyan_tech":  {"name": "江苏精研科技股份有限公司",  "english_name": "Jiangsu Gian Technology Co., Ltd.",                    "short_name": "Gian / 精研科技",     "country": "China",         "region": "East Asia",     "category": "Mech/MIM",         "tier": 2},
 "changxin_tech": {"name": "芜湖长信科技股份有限公司",  "english_name": "Wuhu Token Technology Co., Ltd.",                      "short_name": "Token / 长信科技",    "country": "China",         "region": "East Asia",     "category": "Glass",            "tier": 2},
 "usi":           {"name": "环旭电子股份有限公司",      "english_name": "Universal Scientific Industrial (Shanghai) Co., Ltd.",  "short_name": "USI / 环旭电子",      "country": "Taiwan/China",  "region": "East Asia",     "category": "OSAT/SiP",         "tier": 1},
 # ---- 2026-12 供应链更新新增供应商 ----
 # 前 3 家来自 Apple 官方 2026-10-20 AMP 新闻稿；中 3 家来自 TechInsights iPhone 18 Pro Max 拆解；
 # tata 来自 Economic Times / India Today 等多源一致的印度 iPhone 18 Pro 组装报道。
 "perryman":      {"name": "Perryman Company",           "english_name": "Perryman Company",                               "short_name": "Perryman / 佩里曼",  "country": "USA",           "region": "North America", "category": "Material/Titanium", "tier": 1},
 "qnity":         {"name": "Qnity Electronics",          "english_name": "Qnity Electronics, Inc.",                        "short_name": "Qnity",               "country": "USA",           "region": "North America", "category": "Material/Film",     "tier": 1},
 "coherent":      {"name": "相干公司",                    "english_name": "Coherent Corp.",                                 "short_name": "Coherent / 相干",   "country": "USA",           "region": "North America", "category": "Laser/Optical",     "tier": 1},
 "skyworks":      {"name": "思佳讯解决方案公司",          "english_name": "Skyworks Solutions, Inc.",                       "short_name": "Skyworks / 思佳讯", "country": "USA",           "region": "North America", "category": "Semiconductor/RF",  "tier": 1},
 "qorvo":         {"name": "科沃公司",                    "english_name": "Qorvo, Inc.",                                    "short_name": "Qorvo / 科沃",     "country": "USA",           "region": "North America", "category": "Semiconductor/RF",  "tier": 1},
 "nxp":           {"name": "恩智浦半导体公司",            "english_name": "NXP Semiconductors N.V.",                        "short_name": "NXP / 恩智浦",     "country": "Netherlands",   "region": "Europe",        "category": "Semiconductor",     "tier": 2},
 "tata":          {"name": "塔塔电子私人有限公司",        "english_name": "Tata Electronics Pvt. Ltd.",                     "short_name": "Tata / 塔塔电子",  "country": "India",         "region": "South Asia",    "category": "Assembly",          "tier": 1},
}

# ---------------------------------------------------------------------------
# COMPONENTS  (id -> properties)
#   name = 中文全称 ; english_name = 英文名称
# ---------------------------------------------------------------------------
COMPONENTS = {
 "soc":             {"name": "Apple 自研 SoC 芯片",   "english_name": "Apple Silicon SoC",       "category": "Processor",       "subcategory": "A/M 系列自研芯片"},
 "display_panel":   {"name": "显示面板",              "english_name": "Display Panel",           "category": "Display",         "subcategory": "OLED/LTPO/Mini-LED/LCD/Micro-OLED"},
 "cover_glass":     {"name": "盖板玻璃",              "english_name": "Cover Glass",             "category": "Display",         "subcategory": "Ceramic Shield / 3D玻璃盖板"},
 "cis":             {"name": "摄像头图像传感器",      "english_name": "Camera Image Sensor",     "category": "Optics/Camera",   "subcategory": "CMOS 图像传感器"},
 "lens":            {"name": "镜头",                  "english_name": "Camera Lens",             "category": "Optics/Camera",   "subcategory": "镜头 / Pancake 光学"},
 "ois":             {"name": "光学防抖执行器",        "english_name": "OIS / VCM Actuator",      "category": "Optics/Camera",   "subcategory": "光学防抖 VCM"},
 "dram":            {"name": "DRAM 运行内存",         "english_name": "DRAM",                    "category": "Memory",          "subcategory": "动态随机存取存储器"},
 "nand":            {"name": "NAND 闪存",             "english_name": "NAND Flash",              "category": "Memory",          "subcategory": "存储"},
 "modem":           {"name": "5G 调制解调器",         "english_name": "5G Modem",                "category": "Connectivity",    "subcategory": "基带"},
 "connectivity":    {"name": "无线连接芯片",          "english_name": "Wi-Fi / BT / RF",         "category": "Connectivity",    "subcategory": "Wi-Fi/蓝牙/射频前端"},
 "audio_codec":     {"name": "音频编解码与触觉芯片",  "english_name": "Audio Codec / Haptics",   "category": "Semiconductor",   "subcategory": "音频 / 触觉引擎"},
 "pmic":            {"name": "电源管理芯片",          "english_name": "Power Management IC",     "category": "Semiconductor",   "subcategory": "电源管理"},
 "battery":         {"name": "电池与电源系统",        "english_name": "Battery",                 "category": "Power",           "subcategory": "电芯 / 电源系统"},
 "enclosure":       {"name": "中框与结构件",          "english_name": "Enclosure / Structural",  "category": "Mechanical",      "subcategory": "中框 / 机壳 / 结构件"},
 "fpc":             {"name": "柔性印刷电路板",        "english_name": "Flexible PCB (FPC)",      "category": "PCB",             "subcategory": "柔性电路板"},
 "pcb":             {"name": "刚性 PCB / 载板",       "english_name": "Rigid PCB / Substrate",   "category": "PCB",             "subcategory": "硬板 / 载板(ABF)"},
 "substrate":       {"name": "ABF 封装载板",          "english_name": "ABF Substrate",           "category": "PCB",             "subcategory": "封装载板"},
 "osat":            {"name": "先进封装与测试",        "english_name": "Advanced Packaging / OSAT","category": "Semiconductor",   "subcategory": "先进封装 / 测试"},
 "speaker":         {"name": "扬声器模组",            "english_name": "Speaker Module",          "category": "Acoustics",       "subcategory": "扬声器模组"},
 "mic":             {"name": "MEMS 麦克风",           "english_name": "MEMS Microphone",         "category": "Acoustics",       "subcategory": "麦克风"},
 "sensor_motion":   {"name": "运动与环境传感器",      "english_name": "Motion / MEMS Sensor",    "category": "Sensor",          "subcategory": "运动 / 气压 / IMU"},
 "sensor_bio":      {"name": "生物与健康传感器",      "english_name": "Biometric / Health Sensor","category": "Sensor",          "subcategory": "健康 / 生物传感"},
 "optical_filter":  {"name": "光学滤光片与棱镜",      "english_name": "Optical Filter / Prism",  "category": "Optics/Camera",   "subcategory": "滤光片 / 棱镜"},
 "uwb":             {"name": "超宽带芯片",            "english_name": "UWB Chip",                "category": "Connectivity",    "subcategory": "超宽带"},
 "wireless_charging":{"name": "无线充电模组",         "english_name": "Wireless Charging",       "category": "Power",           "subcategory": "无线充电"},
 "touch":           {"name": "触控模组",              "english_name": "Touch Module",            "category": "Display",         "subcategory": "触控模组"},
 "camera_module":   {"name": "摄像头模组",            "english_name": "Camera Module",           "category": "Optics/Camera",   "subcategory": "摄像头模组"},
 # ---- 2026-09 折叠屏 iPhone Duo 新增零部件 ----
 "foldable_panel":  {"name": "可折叠显示面板",        "english_name": "Foldable OLED Panel",     "category": "Display",         "subcategory": "可折叠 OLED / LTPO"},
 "utg":             {"name": "超薄柔性玻璃(UTG)",     "english_name": "Ultra-Thin Glass (UTG)",  "category": "Display",         "subcategory": "UTG / CPI 膜 / 屏幕支撑板"},
 "hinge":           {"name": "折叠铰链模组",          "english_name": "Foldable Hinge Module",   "category": "Mechanical",      "subcategory": "铰链模组 / 主轴 / MIM 结构件"},
 "esim_module":     {"name": "eSIM 模组(SiP 封装)",   "english_name": "eSIM Module (SiP)",       "category": "Semiconductor",   "subcategory": "eSIM SiP 模组"},
 # ---- 2026-12 新增零部件（官方规格 / AMP 公告 / TechInsights 拆解 / TrendForce 面板研究）----
 "titanium_material": {"name": "钛金属材料",           "english_name": "Titanium Material",       "category": "Material",        "subcategory": "Grade 5 钛（≥80% 回收成分），用于 iPhone Duo 外壳"},
 "variable_aperture": {"name": "可变光圈组件与薄膜",    "english_name": "Variable Aperture Film",  "category": "Optics/Camera",   "subcategory": "48MP Fusion Main 可变光圈先进薄膜/光圈叶片"},
 "vcsel":           {"name": "VCSEL 激光器",           "english_name": "VCSEL Laser",             "category": "Optics/Camera",   "subcategory": "垂直腔面发射激光，Face ID / 灵动岛"},
 "rf_frontend":     {"name": "射频前端模块",            "english_name": "RF Front-End Module",     "category": "Connectivity",    "subcategory": "FEM 功率放大/滤波/切换，含毫米波前端"},
 "nfc_controller":  {"name": "NFC 控制器",             "english_name": "NFC Controller",          "category": "Connectivity",    "subcategory": "近场通信控制芯片"},
 "tandem_oled":     {"name": "双层串联 OLED 面板",      "english_name": "Tandem OLED Panel",       "category": "Display",         "subcategory": "PROLED XDR，氧化物 TFT + 双层串联发光 + 面板内嵌触控"},
}

# component id -> list of (supplier_id, share_or_None, note)
COMP_SUP = {
 "soc":            [("tsmc", 100, "A20 Pro 2nm N2 + WMCM 先进封装（2026-09 首发）；M6 亦为 2nm；3nm N3E/N3P 代工 A19/M5 系列；亚利桑那厂 2026 年为 Apple 生产超 1 亿颗芯片（Apple 官方 2026-10-20）"), ("arm", None, "CPU 架构 IP 授权"), ("apple", None, "自研芯片设计")],
 "display_panel":  [("sdc", None, "OLED/LTPO/Micro-OLED 面板；2026 独家供应 iPad mini (A20 Pro) 8.5\" OLED（OLED-Info / 财联社 / ETNews 多源一致）与折叠 iPhone 内屏"), ("lgd", None, "OLED/AMOLED/Mini-LED 面板；据 ETNews/财联社 2026 独家供应 Apple Watch Series 12 OLED（媒体口径，约 3400 万片）"), ("boe", None, "OLED/LCD 面板(MacBook Air 51%)；2026 下半年未进入苹果主要 OLED 新机名单，2026-12 韩媒报道其获 2027 上半年 11\" iPad Air OLED 认证（尚未发布，未入图）"), ("sharp", None, "Mini-LED(MacBook Pro)"), ("sony", None, "Micro-OLED 内屏(Vision Pro)")],
 "cover_glass":    [("corning", None, "Ceramic Shield 玻璃基材；Apple 官方 2026-10-20 确认肯塔基 Harrodsburg 工厂到 2026 年底前生产全球销售的全部 iPhone（含 iPhone Duo）与 Apple Watch 盖板玻璃"), ("lens_tech", None, "3D 玻璃盖板/金属中框"), ("berne", None, "玻璃盖板")],
 "cis":            [("sony", None, "CMOS 图像传感器(独占高端)"), ("samsung_elec", None, "未来替代供应商"), ("viseira", None, "CIS 后段彩色滤光膜(CF)与晶圆级制程（台积电子公司，承接 Sony iPhone CIS 后段）")],
 "lens":           [("largan", None, "手机镜头"), ("genius", None, "镜头/Pancake 光学(Vision Pro)"), ("sunny", None, "镜头"), ("zhaowei", None, "Vision Pro 瞳距(IPD)调节模组独家供应商（微型驱动/齿轮箱，移动光学组件）")],
 "ois":            [("alps", None, "OIS/VCM 执行器"), ("mitsumi", None, "OIS/VCM 执行器")],
 "dram":           [("samsung_elec", None, "DRAM 第一大供应商(~60-70%)"), ("skhynix", None, "DRAM"), ("micron", None, "DRAM")],
 "nand":           [("samsung_elec", None, "NAND"), ("skhynix", None, "NAND"), ("kioxia", None, "NAND(~35%)"), ("wdc", None, "NAND/SanDisk"), ("micron", None, "NAND")],
 "modem":          [("apple", None, "C1/C1X/C2 自研基带：C2 用于 iPhone 18 Pro、iPhone Duo 及非美版 iPhone 18 Pro Max（Apple 官方规格 + TechInsights 核验）"), ("qualcomm", None, "5G 基带；TechInsights 拆解确认美国版 iPhone 18 Pro Max (A3473) 仍搭载 Snapdragon X80 / SDX80M")],
 "connectivity":   [("apple", None, "N1/N2 自研无线连接芯片（Wi-Fi 7 / 蓝牙 6 / Thread）；TechInsights A3473 拆解确认 N1 模块 339M00479"), ("broadcom", None, "Wi-Fi/蓝牙/射频"), ("qualcomm", None, "射频前端")],
 "audio_codec":    [("cirrus", None, "音频编解码/触觉")],
 "pmic":           [("ti", None, "电源管理 IC（TechInsights A3473 拆解确认 CP3201A0R4 / TPS658A0M）"), ("st", None, "电源/无线充电（TechInsights A3473 拆解确认 STM1A3IP）"), ("apple", None, "PMIC")],
 "battery":        [("desay", None, "电池电芯/电源系统"), ("sunwoda", None, "电池"), ("atl", None, "电池"), ("tdk", None, "电池/被动件")],
 "enclosure":      [("catcher", None, "金属机壳"), ("lens_tech", None, "金属中框/玻璃"), ("changying", None, "结构件"), ("lingyi", None, "结构件/模组"), ("byd_e", None, "结构件/组装"), ("foxconn", None, "金属机身")],
 "fpc":            [("zhending", None, "柔性电路板 FPC"), ("flexium", None, "FPC"), ("dongshan", None, "FPC/组件")],
 "pcb":            [("unimicron", None, "PCB/载板"), ("nanya_pcb", None, "PCB"), ("shennan", None, "PCB"), ("ibiden", None, "ABF 载板")],
 "substrate":      [("ibiden", None, "ABF 载板"), ("unimicron", None, "载板"), ("nanya_pcb", None, "载板")],
 "osat":           [("ase", None, "先进封装/测试(InFO/CoWoS)"), ("amkor", None, "先进封装/测试；Apple 官方 2026-10-20 确认亚利桑那 Peoria 新厂 Apple 将为首批客户之一（一期/二期预计支持 3500+ 本地岗位）")],
 "speaker":        [("goertek", None, "扬声器模组"), ("aac", None, "声学元件"), ("luxshare", None, "声学/模组")],
 "mic":            [("knowles", None, "MEMS 麦克风"), ("goertek", None, "MEMS 麦克风(歌尔微)"), ("aac", None, "麦克风")],
 "sensor_motion":  [("bosch", None, "运动/气压传感器"), ("st", None, "传感器"), ("tdk", None, "传感器/IMU")],
 "sensor_bio":     [("st", None, "健康/生物传感器"), ("ams", None, "光学/环境传感器")],
 "optical_filter": [("crystal", None, "光学滤光片/棱镜"), ("lante", None, "光学元件")],
 "uwb":            [("st", None, "U2 超宽带芯片"), ("apple", None, "UWB 设计"), ("murata", None, "UWB 超宽带模块（基于 NXP 方案），用于 iPhone / AirTag 等空间感知"),
                    ("usi", None, "UWB 超宽带模块 SiP 封装（iPhone 16 Pro 拆解确认 USI 超宽带模块）—— 环旭是封测/SiP 厂，非 eSIM 芯片供应商")],
 "wireless_charging":[("st", None, "无线充电控制器"), ("broadcom", None, "无线充电")],
 "touch":          [("gis", None, "触控模组"), ("lgd", None, "触控显示")],
 "camera_module":  [("cowell", None, "摄像头模组"), ("lgd", None, "模组")],
 # ---- 2026-09 折叠屏 iPhone Duo ----
 # 苹果从不披露折叠屏逐项供应商，以下归属均标注置信度，勿当作已官宣事实。
 # 重要纪律：A 股公司公告受保密协议约束，通常只披露「某大客户」或「折叠屏客户」，
 # 不会点名苹果。故凡注明「未点名客户」者，公司公告只能证实其确有相关产品/产能，
 # 「供应给苹果」属推断而非事实——不可写成已确认。
 "foldable_panel": [("sdc", None, "iPhone Duo 7.6\" 内屏可折叠 OLED（官方仅确认尺寸，供应商为 UBI Research 口径：2026 约 800 万块 / 2027 目标 1500 万块）"),
                    ("lgd", None, "iPhone Duo 5.4\" 外屏 OLED（推断，未官宣）")],
 "utg":            [("lens_tech", None, "UTG 超薄柔性玻璃、CPI 膜、UTG 支撑板、3D 玻璃盖板（公司 2026-08 投资者交流称「向某大客户折叠屏项目」供货，未点名苹果，供苹果系推断）"),
                    ("changxin_tech", None, "UTG 超薄柔性玻璃（2–20 英寸 / 30–100μm，R0.5mm 200K+ 弯折；公司 2025 年报口径；业绩说明会称苹果是重要终端客户，但未确认供折叠屏 UTG）")],
 "hinge":          [("amphenol", None, "折叠屏铰链一级供应商（CINNO Research 首席分析师口径，未官宣）"),
                    ("shinzushing", None, "折叠屏铰链一级供应商（CINNO Research 首席分析师口径，未官宣）"),
                    ("lingyi", None, "铰链精密结构件、屏幕支撑板、超薄均热板、不锈钢电池壳模组（2026-09-04 机构调研；未点名客户，供苹果系推断）"),
                    ("yian_tech", None, "铰链液态金属(非晶合金)主轴结构件（2026 半年报确认折叠屏铰链结构件批量供货、与安费诺合作；但未点名苹果，供苹果系推断）"),
                    ("jingyan_tech", None, "铰链 MIM 精密结构件（2026 半年报仅表述为对折叠屏行业的预期，未披露具体客户，属最弱一档）")],
 # eSIM 安全元件：iPhone 13–16 系列经 iFixit 拆解确认采用意法半导体 ST33J。
 # 网传「环旭电子独家供应苹果 eSIM 模组」不成立——环旭 2025-10-17 在上证 e 互动
 # 公开否认（「尚未有独立的 eSIM 模组应用于客户的端侧产品」「尚未有 eSIM 模组
 # 应用于智能手机」），2026 半年报与 7 月机构调研亦无 eSIM 模组业务表述；
 # 该传闻源头为互相转载的荐股社区帖，不予采信。环旭改挂 uwb（见上，拆解确认）。
 "esim_module":    [("st", None, "eSIM 安全元件 ST33J（iPhone 13–16 系列 iFixit 拆解确认；2026 新品尚未拆解，按历史沿用推断）")],
 # ---- 2026-12 新增零部件的供应关系 ----
 # 前 3 条为 Apple 官方 2026-10-20 AMP 新闻稿点名（高置信）；
 # rf_frontend / nfc_controller 来自 TechInsights A3473 拆解确认（具体型号级）；
 # tandem_oled 来自 TrendForce 2026-10-29 与多家韩媒交叉确认。
 "titanium_material": [("perryman", None, "Apple 官方 AMP 公告（2026-10-20）：宾夕法尼亚州 Houston 工厂熔炼/锻造/轧制 Grade 5 钛，至少 80% 回收成分，用于 iPhone Duo 外壳；苹果三年承诺最高 1 亿美元")],
 "variable_aperture": [("qnity", None, "Apple 官方 AMP 公告（2026-10-20）：美国生产 iPhone 18 Pro 48MP Fusion Main 可变光圈系统所需先进薄膜")],
 "vcsel":           [("coherent", None, "Apple 官方 AMP 公告（2026-10-20）：得州 Sherman 工厂供应 VCSEL 激光技术，用于 iPhone/iPad Face ID 与 iPhone 18 Pro/Pro Max 灵动岛")],
 "rf_frontend":     [("broadcom", None, "AFEM-8257 / AFEM-8267（TechInsights iPhone 18 Pro Max A3473 拆解确认）；科罗拉多 Fort Collins 15 亿美元扩产、多年协议 >150 亿颗美国制造射频芯片（Apple 官方 2026-10-20）"),
                     ("skyworks", None, "SKY58480-14 射频前端模块（TechInsights A3473 拆解确认）"),
                     ("qorvo", None, "QM6308A 射频前端模块（TechInsights A3473 拆解确认）"),
                     ("qualcomm", None, "SDR875 射频收发器与 converged RF（TechInsights A3473 拆解确认）")],
 "nfc_controller":  [("nxp", None, "NFC 控制器（45V306，TechInsights A3473 拆解确认）")],
 "tandem_oled":     [("sdc", None, "MacBook Pro with PROLED XDR Display 双层串联 OLED 独家面板供应商，韩国牙山 G8.6 A6 产线 Phase1 为 Apple 专线（TrendForce 2026-10-29；非排他协议，系技术/良率与先发形成的独家格局）")],
}

# ---------------------------------------------------------------------------
# PRODUCTION_BASES  (苹果产品生产基地 / 总装厂 — 研究中台新增的「第 3.5 层」)
# 字段：
#   id, name, city, province, country, operator(既有 Supplier id),
#   products(归一化到产品线枚举 iPhone/Mac/iPad/Wearable/Spatial/Audio/Home),
#   role, confidence(high/medium/low), sources(BASE_SOURCES 的 id 列表), notes?
# 重要：Apple 不逐厂披露产量与型号分配，下方 base→product 归属为「EMS + 所在地」推断，
# 非官方逐厂清单；置信度见 confidence_legend。每条边均带 sources 以便追溯。
# 运营商(operator)严格映射到 SUPPLIERS 中既有 id（foxconn/pegatron/luxshare/quanta/apple），
# 不引入未经核实的新供应商；Tata/和硕印度合资等仅于 notes 中说明，不新建孤立节点。
# ---------------------------------------------------------------------------
CONF = {"high": "high", "medium": "medium", "low": "low"}
PRODUCTION_BASES = [
 {"id": "base_zhengzhou_cn", "name": "郑州富士康科技园（iPhone City）", "city": "郑州", "province": "河南",
  "country": "中国", "operator": "foxconn", "products": ["iPhone", "iPad"], "role": "iPhone Pro/Pro Max 主力总装；亦参与 iPad 总装", "confidence": "high",
  "sources": ["base_appleinsider", "base_techbloat", "base_deluair"]},
 {"id": "base_shenzhen_cn", "name": "深圳富士康（观澜等）", "city": "深圳", "province": "广东",
  "country": "中国", "operator": "foxconn", "products": ["iPhone", "iPad"], "role": "iPhone 总装；深圳另设苹果应用研究实验室（测 iPhone/iPad，非 Vision Pro 总装）", "confidence": "high",
  "sources": ["base_appleinsider", "base_jingjiribao"],
  "notes": "深圳为苹果在华研发+组装重镇，邻近近 200 家供应商；Vision Pro 成品总装不在深圳（已于图中剔除 Spatial 归属）。"},
 {"id": "base_chengdu_cn", "name": "成都富士康科技园（鸿富成）", "city": "成都", "province": "四川",
  "country": "中国", "operator": "foxconn", "products": ["iPad", "Mac", "Wearable"], "role": "iPad 全球约 60%、MacBook 全球约 50% 产自成都高新区；亦总装 Apple Watch", "confidence": "high",
  "sources": ["base_china", "base_jingjiribao", "base_sogou"],
  "notes": "官方/半官方媒体（中国网、经济日报、成都高新区）交叉确认 iPad/MacBook 占比；升级为高置信。"},
 {"id": "base_shanghai_cn", "name": "上海和硕（Pegatron）", "city": "上海", "province": "上海",
  "country": "中国", "operator": "pegatron", "products": ["iPhone", "iPad"], "role": "iPhone 总装（部分机型）；亦参与 iPad 总装", "confidence": "high",
  "sources": ["base_appleinsider", "base_techbloat"]},
 {"id": "base_kunshan_cn", "name": "昆山/无锡立讯精密（Luxshare）", "city": "昆山/无锡", "province": "江苏",
  "country": "中国", "operator": "luxshare", "products": ["iPhone"], "role": "高毛利 tier 总装（曾总装 iPhone Plus 系列）", "confidence": "medium",
  "sources": ["base_deluair", "base_appleinsider"]},
 {"id": "base_taiwan_quanta", "name": "台湾广达（Quanta）", "city": "台湾", "province": "",
  "country": "中国台湾", "operator": "quanta", "products": ["Mac", "Wearable"], "role": "MacBook / Mac Studio 总装；亦参与 Apple Watch 总装", "confidence": "high",
  "sources": ["base_appleinsider", "base_ifeng"]},
 {"id": "base_tamilnadu_in", "name": "泰米尔纳德邦（Foxconn Sriperumbudur；Tata Pegatron 金奈）", "city": "Sriperumbudur/Chennai", "province": "Tamil Nadu",
  "country": "印度", "operator": "foxconn", "products": ["iPhone", "iPad"], "role": "印度 iPhone 主力基地之一（Foxconn 占印度出口约 52%）；2026-09 起与 Tata 共同承担 iPhone 18 Pro/Pro Max 首发日生产并包机出口（约 80–90% 出口）；Tata Pegatron 金奈厂总装标准版 iPhone + iPad", "confidence": "high",
  "sources": ["base_hindustantimes", "base_outlookbiz", "base_nfnews", "base_india_2026"]},
 {"id": "base_karnataka_in", "name": "卡纳塔克邦（Foxconn Devanahalli；Tata Narasapura/Hosur）", "city": "Bengaluru/Narasapura/Hosur", "province": "Karnataka",
  "country": "印度", "operator": "foxconn", "products": ["iPhone", "iPad"], "role": "Foxconn Devanahalli 为富士康全球第二大厂，保印度约 20% iPhone 产能；Tata 整合原纬创厂 + Hosur 外壳，参与 iPhone 18 Pro/Pro Max 组装（海得拉巴 Foxconn 新厂在建）", "confidence": "medium",
  "sources": ["base_outlookbiz", "base_nfnews", "base_deluair", "base_india_2026"],
  "notes": "Tata 经收购纬创(2024)与参股和硕印度(2025.1)整合三家印度 iPhone 组装厂，并在 iPhone 18 Pro/Pro Max 的 ASSEMBLED_BY 边中单列为供应商节点；本基地 operator 仍记为 foxconn（该邦主要代工主体）。"},
 {"id": "base_telangana_in", "name": "特伦甘纳邦海得拉巴（Foxconn Hyderabad）", "city": "Hyderabad", "province": "Telangana",
  "country": "印度", "operator": "foxconn", "products": ["Audio"], "role": "自 2025-03 起总装 AirPods 4 与 AirPods Pro 3；亦规划 iPhone/组件", "confidence": "high",
  "sources": ["base_appleinsider", "base_deluair"]},
 {"id": "base_bacninh_vn", "name": "北宁省（Foxconn/Luxshare/Goertek）", "city": "Bac Ninh", "province": "Bac Ninh",
  "country": "越南", "operator": "foxconn", "products": ["Audio", "Wearable", "Spatial", "Mac", "iPad", "Home"], "role": "越南北部消费电子聚集带核心；AirPods/Watch/VR 头显与 MacBook/iPad 模块；2026-10 报道称歌尔等承接智能家居声学/组装", "confidence": "medium",
  "sources": ["base_sav", "base_itpc", "base_itpc_goertek", "base_home_media"],
  "notes": "Home 归属仅据 2026-10 经济日报/证券日报产业链报道，未逐厂确认，置信度低于其他产品线。"},
 {"id": "base_bacgiang_vn", "name": "北江省（立讯 Quang Chau；Foxconn Dinh Tram）", "city": "Bac Giang", "province": "Bac Giang",
  "country": "越南", "operator": "luxshare", "products": ["Audio", "Wearable", "iPad", "Home"], "role": "Luxshare 北江厂为 AirPods Pro / AirPods 4 主力；亦扩产 Apple Watch；Foxconn 同省有 iPad/MacBook 线；2026-10 报道称立讯承担部分家居硬件组装", "confidence": "medium",
  "sources": ["base_deluair", "base_itpc", "base_aiqicha", "base_home_media"],
  "notes": "Home 归属仅据 2026-10 经济日报/证券日报产业链报道，未逐厂确认。"},
 {"id": "base_nghean_vn", "name": "义安省（立讯 Luxshare）", "city": "Nghe An", "province": "Nghe An",
  "country": "越南", "operator": "luxshare", "products": ["Wearable"], "role": "Luxshare 规划 1.5 亿美元建 Apple Watch 产线（2026 中投产）", "confidence": "low",
  "sources": ["base_itpc"], "notes": "多为扩产规划，实际量产时间以前瞻为主。"},
 {"id": "base_quangninh_vn", "name": "广宁省（Foxconn）", "city": "Quang Ninh", "province": "Quang Ninh",
  "country": "越南", "operator": "foxconn", "products": ["Mac", "iPad"], "role": "Foxconn 2.5 亿美元项目，MacBook/iPad 组装", "confidence": "medium",
  "sources": ["base_aiqicha", "base_itpc"]},
 {"id": "base_haiphong_vn", "name": "海防市（和硕 Pegatron Nam Dinh Vu）", "city": "Hai Phong", "province": "Hai Phong",
  "country": "越南", "operator": "pegatron", "products": ["Mac", "iPad"], "role": "Pegatron 越南计算/电信产线", "confidence": "low",
  "sources": ["base_sav"]},
 {"id": "base_houston_us", "name": "休斯顿（Apple 园区 / Foxconn Texas）", "city": "Houston", "province": "Texas",
  "country": "美国", "operator": "foxconn", "products": ["Mac"], "role": "2026-12-15 Apple 官方宣布 Mac mini 已在此启动最终组装并出货美国客户（M6/M5 Pro）；园区同时生产 AI 服务器，8 月启用先进制造中心（AMC）", "confidence": "high",
  "sources": ["base_stheadline", "base_tomshardware", "base_cool3c", "base_apple_houston"],
  "notes": "Apple 官方 Newsroom 2026-12-15 确认首发美国本土组装；Foxconn 运营产线（MacRumors 引 Apple 2026-02 公告）；美国本土产能占全部 Mac mini 比例未披露，亚洲产线继续供应其他地区。"},
 {"id": "base_cork_ie", "name": "科克（Apple 自有工厂）", "city": "Cork", "province": "",
  "country": "爱尔兰", "operator": "apple", "products": ["Mac"], "role": "为欧洲/中东/非洲市场总装定制配置 iMac（标准配置仍由中国伙伴总装）", "confidence": "high",
  "sources": ["base_appleinsider", "base_ifeng"]},
 {"id": "base_brazil_br", "name": "巴西（Foxconn 圣保罗州）", "city": "Jundiaí/São Paulo", "province": "São Paulo",
  "country": "巴西", "operator": "foxconn", "products": ["iPhone"], "role": "为巴西本地市场总装低端 iPhone，规避高额进口税（非出口导向）", "confidence": "medium",
  "sources": ["base_appleinsider", "base_aiqicha_rank"]},
]

# ---------------------------------------------------------------------------
# PRODUCTS  (attribute-rich)
# id, name(全称/型号), product_line, english_name, alias(别名/代号),
# release_date(发布时间), release_year, status, soc, display, price_usd,
# assembly[list], components[list]
# ---------------------------------------------------------------------------
# 特定产品的代工关系来源（默认 SRC_ASSEMBLY，见下方）；仅用于媒体爆料级的新品代工归属，
# 避免把未经 Apple Supplier List / Nikkei 直接证实的组装边误标为这两者。
ASSEMBLY_SOURCE = {}

def P(pid, name, line, en, alias, rdate, yr, status, soc, disp, price, assembly, comps, asrc=None):
    if asrc:
        ASSEMBLY_SOURCE[pid] = asrc
    return {"id": pid, "name": name, "product_line": line, "english_name": en,
            "alias": alias, "release_date": rdate, "release_year": yr, "status": status,
            "soc": soc, "display": disp, "price_usd": price,
            "assembly": assembly, "components": comps}

PHONE_COMP = ["soc","display_panel","cover_glass","cis","lens","ois","dram","nand",
              "modem","connectivity","audio_codec","pmic","battery","enclosure",
              "fpc","pcb","substrate","osat","speaker","mic","sensor_motion",
              "optical_filter","uwb"]
MAC_COMP   = ["soc","display_panel","cover_glass","dram","nand","connectivity",
              "pmic","battery","enclosure","fpc","pcb","substrate","osat","speaker","mic","sensor_motion"]
PAD_COMP   = ["soc","display_panel","cover_glass","dram","nand","pmic","battery",
              "enclosure","fpc","touch","speaker","mic","sensor_motion"]
# iPhone Duo：在直板机基础上叠加折叠屏专属四件。
# 保留 display_panel / cover_glass —— 它们代表 5.4" 外屏及其盖板；
# foldable_panel / utg 专指 7.6" 可折叠内屏与超薄柔性玻璃。
DUO_COMP   = PHONE_COMP + ["foldable_panel", "utg", "hinge", "esim_module", "titanium_material"]
# iPhone 18 Pro 系列（TechInsights A3473 拆解确认的射频前端/NFC/VCSEL/可变光圈）
PHONE_18PRO_COMP = PHONE_COMP + ["rf_frontend", "nfc_controller", "vcsel", "variable_aperture"]
# MacBook Pro PROLED XDR：以双层串联 OLED 替代常规 display_panel（触控内嵌于面板，不外挂触控模组）
TANDEM_MAC_COMP = [c for c in MAC_COMP if c != "display_panel"] + ["tandem_oled"]
# 2026-12 新增 BOM 模板（按官方规格中明确存在的部件归纳，仍属模板套用，非逐型号拆解）
HOME_HUB_COMP = ["soc","display_panel","cover_glass","cis","lens","optical_filter","dram","nand",
                 "connectivity","pmic","enclosure","fpc","pcb","speaker","mic","sensor_motion"]
TV_BOX_COMP   = ["soc","dram","nand","connectivity","pmic","enclosure","fpc","pcb","mic"]
SPEAKER_COMP  = ["soc","speaker","mic","pmic","connectivity","enclosure","uwb"]
DISPLAY_COMP  = ["display_panel","cover_glass","cis","lens","speaker","mic","pmic","enclosure","fpc","pcb"]
AIRPODS_MAX_COMP = ["soc","speaker","mic","battery","pmic","connectivity","enclosure","sensor_motion"]

PRODUCTS = [
 # ---- iPhone ----
 # 2026-09-09 发布（Apple Park，新任 CEO John Ternus 首场发布会，主题 Surprise and Shine）
 # 本代起标准版 iPhone 18 / 18e / Air 2 推迟至 2027 年春季，秋季仅发 Pro 系列与折叠屏。
 P("iphone_18_pro",  "iPhone 18 Pro",        "iPhone", "iPhone 18 Pro", "A20 Pro 2nm + C2 自研基带 + N1；可变光圈 48MP Fusion Main；印度首发日由 Foxconn/Tata 生产并出口（Economic Times/India Today）", "2026-09-09", 2026, "在售", "A20 Pro", "6.3\" LTPO OLED (SDC/LGD)", 1199, ["foxconn","luxshare","pegatron","tata"], PHONE_18PRO_COMP),
 P("iphone_18_pmax", "iPhone 18 Pro Max",    "iPhone", "iPhone 18 Pro Max", "美国版仍搭载 Qualcomm Snapdragon X80 基带，其他地区为 Apple C2（Apple 规格页 + TechInsights A3473 拆解）；印度首发日由 Foxconn/Tata 生产", "2026-09-09", 2026, "在售", "A20 Pro", "6.9\" LTPO OLED (SDC/LGD)", 1299, ["foxconn","luxshare","pegatron","tata"], PHONE_18PRO_COMP),
 P("iphone_duo",     "iPhone Duo",           "iPhone", "iPhone Duo", "苹果首款折叠屏（书本式内折）；2026-09-09 发布，10-16 预购、10-23 发售；Grade 5 钛金属外壳由 Perryman 供应（Apple 官方 2026-10-20）；不在印度生产。iPhone Ultra / iPhone Fold 为发布前传闻名", "2026-09-09", 2026, "在售", "A20 Pro", "7.6\" 可折叠 OLED(内) + 5.4\" OLED(外) (SDC)", 1999, ["foxconn"], DUO_COMP),
 P("iphone_17",      "iPhone 17",            "iPhone", "iPhone 17", "", "2025-09-09", 2025, "在售", "A19",      "6.3\" OLED (SDC/LGD/BOE)", 799, ["foxconn","luxshare","pegatron"], PHONE_COMP),
 # 2026-03-02 发布、03-11 发售（Apple 官方 Newsroom）；A19 + C1X 自研基带，256GB 起步。
 # 价格：首发 $599，Apple Store 美国 2026-12-30 现价 From $699。
 P("iphone_17e",     "iPhone 17e",           "iPhone", "iPhone 17e", "2026-03 首发价 $599；Apple Store 美国 2026-12-30 现价 From $699", "2026-03-02", 2026, "在售", "A19 / C1X", "6.1\" 超视网膜 XDR OLED (Ceramic Shield 2)", 699, ["foxconn","luxshare","pegatron"], PHONE_COMP),
 P("iphone_17_air",  "iPhone 17 Air",        "iPhone", "iPhone 17 Air", "iPhone 17 Slim (发布前代号)", "2025-09-09", 2025, "在售", "A19", "6.6\" OLED 超薄 (SDC/LGD/BOE)", 999, ["foxconn","luxshare","pegatron"], PHONE_COMP),
 P("iphone_17_pro",  "iPhone 17 Pro",        "iPhone", "iPhone 17 Pro", "", "2025-09-09", 2025, "停产", "A19 Pro", "6.3\" LTPO OLED (SDC/LGD/BOE)", 1099, ["foxconn","luxshare","pegatron"], PHONE_COMP),
 P("iphone_17_pmax", "iPhone 17 Pro Max",    "iPhone", "iPhone 17 Pro Max", "", "2025-09-09", 2025, "停产", "A19 Pro", "6.9\" LTPO OLED (SDC/LGD)", 1199, ["foxconn","pegatron"], PHONE_COMP),
 # ---- Mac ----
# 2025-10-15：M5 首发（14" MacBook Pro，官方 Newsroom 确认），同批还有 iPad Pro 与 Vision Pro。
# 2026-03-04：MacBook Air / MacBook Pro 全系转 M5，并新增入门线 MacBook Neo。
# 2026-08-25 / 08-26：Mac mini 与 Mac Studio 更新（官网标注 New，价格已上调）。
# 价格来源：Apple 美国官网当前在售价（USD 起售价）。同尺寸高低配的分别定价若官网未单列，
#          按同代定价结构推断并在此标注「推断价」，勿当作已确认值。
P("macbook_neo",    "MacBook Neo",            "Mac", "MacBook Neo (A18 Pro)", "", "2026-03-04", 2026, "在售", "A18 Pro", "13.0\" LCD 2408×1506 500 尼特", 699, ["foxconn"], MAC_COMP),
 P("mba_13_m5",      "MacBook Air 13\" (M5)",  "Mac", "MacBook Air 13-inch (M5)", "", "2026-03-04", 2026, "在售", "M5", "13.6\" LCD (BOE)", 1299, ["foxconn","wistron"], MAC_COMP),
 P("mba_15_m5",      "MacBook Air 15\" (M5)",  "Mac", "MacBook Air 15-inch (M5)", "", "2026-03-04", 2026, "在售", "M5", "15.3\" LCD (BOE)", 1499, ["foxconn","wistron"], MAC_COMP),
 P("mbp_14_m5",      "MacBook Pro 14\" (M5)",  "Mac", "MacBook Pro 14-inch (M5)", "", "2025-10-15", 2025, "在售", "M5/M5 Pro/M5 Max", "14.2\" Mini-LED (Sharp/LGD)", 1999, ["foxconn","wistron"], MAC_COMP),
 P("mbp_16_m5",      "MacBook Pro 16\" (M5)",  "Mac", "MacBook Pro 16-inch (M5)", "", "2026-03-04", 2026, "在售", "M5 Pro/M5 Max", "16.2\" Mini-LED (Sharp/LGD)", 2699, ["foxconn","wistron"], MAC_COMP),
 # 2026-10-27 发布、11-06 发售（Apple 官方 Newsroom；Apple Store 美国 2026-12-30 核价）
 P("imac_24_m6",     "iMac 24\" (M6)",        "Mac", "iMac 24-inch (M6)", "10 核 M6 $1499 起；12 核 $1699；替代 iMac 24\" (M4)", "2026-10-27", 2026, "在售", "M6", "24\" 4.5K Retina 500 尼特", 1499, ["foxconn"], MAC_COMP),
 P("mbp_14_m6",      "MacBook Pro 14\" (M6)", "Mac", "MacBook Pro 14-inch (M6)", "12 核 CPU / 12 核 GPU，续航最长 24 小时；Apple Store 美国 From $1999", "2026-10-27", 2026, "在售", "M6", "14.2\" Liquid Retina XDR（可选纳米纹理）", 1999, ["foxconn","wistron"], MAC_COMP),
 # 2026-10-28 发布、11-06 发售：官方名称 MacBook Pro with PROLED XDR Display；
 # 14\"/16\" 两种尺寸，配 M5 Pro / M5 Max，并非 M6；双层串联 OLED、触控、2000 尼特峰值、10,000,000:1 对比度。
 P("mbp_proled_xdr", "MacBook Pro (PROLED XDR 显示屏)", "Mac", "MacBook Pro with PROLED XDR Display", "14\"/16\"，M5 Pro/M5 Max；Apple Store 美国 From $2899（14\" M5 Pro 起）；双层串联 OLED 面板由三星显示独家供应（TrendForce 2026-10-29）", "2026-10-28", 2026, "在售", "M5 Pro/M5 Max", "14.2\"/16.2\" 双层串联 OLED PROLED XDR 2000 尼特 120Hz", 2899, ["foxconn","wistron"], TANDEM_MAC_COMP),
 P("imac_24_m4",     "iMac 24\" (M4)",        "Mac", "iMac 24-inch (M4)", "已被 iMac 24\" (M6) 取代下架（Apple Store 美国 2026-12-30 核）", "2024-10-30", 2024, "停产", "M4", "24\" 4.5K LCD 500 尼特（可选纳米纹理玻璃）", 1499, ["foxconn"], MAC_COMP),
 P("macmini_2026",   "Mac mini (2026)",        "Mac", "Mac mini (2026)", "2026-08-25 官方新闻稿确认 M6 或 M5 Pro；2026-09-22 发售（Apple Store 美国 2026-12-30 现价 From $899）", "2026-08-25", 2026, "在售", "M6/M5 Pro", "-", 899, ["foxconn"], MAC_COMP),
 P("macstudio_2026", "Mac Studio (2026)",      "Mac", "Mac Studio (2026)", "2026-08-25 官方新闻稿确认 M5 Max / M5 Ultra；2026-09-22 发售（Apple Store 美国 2026-12-30 现价 From $2499）", "2026-08-25", 2026, "在售", "M5 Max/M5 Ultra", "-", 2499, ["foxconn"], MAC_COMP),
 # 2026-03-03 发布、03-11 发售（Apple 官方 Newsroom）：Studio Display 升级雷电 5 与 12MP Center Stage；
 # 全新 Studio Display XDR 采用 27" 5K mini-LED 2304 分区 / 120Hz / 2000 尼特 HDR 峰值，替代 Pro Display XDR。
 # 组装沿用 Apple 显示器代工体系（推断，未逐型号核实）。
 P("studiodisplay_2026","Studio Display (2026)","Mac", "Studio Display", "27\" 5K 600 尼特、12MP Center Stage 摄像头、雷雳 5；组装按 Apple 显示器代工体系沿用推断", "2026-03-03", 2026, "在售", "-", "27\" 5K Liquid Retina LCD 600 尼特", 1599, ["foxconn"], DISPLAY_COMP),
 P("studiodisplay_xdr","Studio Display XDR",   "Mac", "Studio Display XDR", "取代 Pro Display XDR；$3299 为含可调倾斜/高度支架配置（VESA 版 $2899）；组装按 Apple 显示器代工体系沿用推断", "2026-03-03", 2026, "在售", "-", "27\" 5K mini-LED 2304 分区 2000 尼特 HDR 120Hz", 3299, ["foxconn"], DISPLAY_COMP),
 # 以下 M4 世代机型随 M5 上市下架；Mac Pro 已从 Apple 官网产品线移除（无继任机型）。
 P("mba_13_m4",      "MacBook Air 13\" (M4)", "Mac", "MacBook Air 13-inch (M4)", "", "2025-03-05", 2025, "停产", "M4", "13.6\" LCD (BOE)", 999, ["foxconn","wistron"], MAC_COMP),
 P("mba_15_m4",      "MacBook Air 15\" (M4)", "Mac", "MacBook Air 15-inch (M4)", "", "2025-03-05", 2025, "停产", "M4", "15.3\" LCD (BOE)", 1199, ["foxconn","wistron"], MAC_COMP),
 P("mbp_14_m4",      "MacBook Pro 14\" (M4)", "Mac", "MacBook Pro 14-inch (M4)", "", "2024-10-30", 2024, "停产", "M4/M4 Pro/M4 Max", "14.2\" Mini-LED (Sharp/LGD)", 1599, ["foxconn","wistron"], MAC_COMP),
 P("mbp_16_m4",      "MacBook Pro 16\" (M4)", "Mac", "MacBook Pro 16-inch (M4)", "", "2024-10-30", 2024, "停产", "M4 Pro/M4 Max", "16.2\" Mini-LED (Sharp/LGD)", 2499, ["foxconn","wistron"], MAC_COMP),
 P("macmini_m4",     "Mac mini (M4)",         "Mac", "Mac mini (M4)", "", "2024-10-29", 2024, "停产", "M4/M4 Pro", "-", 599, ["foxconn"], MAC_COMP),
 P("macstudio_m4",   "Mac Studio (M4 Max)",   "Mac", "Mac Studio (M4 Max)", "", "2025-03-05", 2025, "停产", "M4 Max/M3 Ultra", "-", 1999, ["foxconn"], MAC_COMP),
 P("macpro_m2u",     "Mac Pro (M2 Ultra)",    "Mac", "Mac Pro (M2 Ultra)", "", "2023-06-05", 2023, "停产", "M2 Ultra", "-", 6999, ["foxconn"], MAC_COMP),
 # ---- iPad ----
 # 2025-10-15 与 M5 MacBook Pro / Vision Pro 同批发布；官方 Newsroom 确认搭载 M5。
 # 该代同时换用自研 N1 无线芯片（Wi-Fi 7）与 C1X 蜂窝调制解调器。
 # 价格：Apple 美国官网 2026-09-15 在售价「iPad Pro From $1,199」为硬证据，对应 11 英寸机型；
 #       13 英寸官网列表页未单列，按同代 11 到 13 英寸的 $300 价差结构推为 $1,499，标注为推断值。
 # 注：M4 世代 11 英寸起价 $999，故 M5 世代实为涨价 $200。
 P("ipadpro_11_m5",  "iPad Pro 11\" (M5)",    "iPad", "iPad Pro 11-inch (M5)", "官网在售价 From $1,199（2026-09-15 核）", "2025-10-15", 2025, "在售", "M5", "11\" Ultra Retina XDR Tandem OLED (SDC/LGD)", 1199, ["foxconn"], PAD_COMP),
 P("ipadpro_13_m5",  "iPad Pro 13\" (M5)",    "iPad", "iPad Pro 13-inch (M5)", "价格按 11 到 13 英寸价差结构推断，待官网单列价核实", "2025-10-15", 2025, "在售", "M5", "13\" Ultra Retina XDR Tandem OLED (SDC/LGD)", 1499, ["foxconn"], PAD_COMP),
 P("ipadpro_11_m4",  "iPad Pro 11\" (M4)",    "iPad", "iPad Pro 11-inch (M4)", "", "2024-05-07", 2024, "停产", "M4", "11\" Tandem OLED (SDC/LGD)", 999, ["foxconn"], PAD_COMP),
 P("ipadpro_13_m4",  "iPad Pro 13\" (M4)",    "iPad", "iPad Pro 13-inch (M4)", "", "2024-05-07", 2024, "停产", "M4", "13\" Tandem OLED (SDC/LGD)", 1299, ["foxconn"], PAD_COMP),
 P("ipadair_11_m3",  "iPad Air 11\" (M3)",    "iPad", "iPad Air 11-inch (M3)", "", "2025-03-04", 2025, "停产", "M3", "11\" LCD", 599, ["foxconn"], PAD_COMP),
 P("ipadair_13_m3",  "iPad Air 13\" (M3)",    "iPad", "iPad Air 13-inch (M3)", "", "2025-03-04", 2025, "停产", "M3", "13\" LCD", 799, ["foxconn"], PAD_COMP),
 # 2026-03 换代：官网文案「Now supercharged by M4」，并新增 N1 无线芯片（Wi-Fi 7）与 C1X 蜂窝调制解调器。
 # 发布月依据：Apple 环保报告文件名 iPad_Air_11-inch_and_13-inch_M4_PER_Mar2026.pdf；精确发布日待核。
 # 价格：官网 2026-09-15「From $749」为 11 英寸硬证据；13 英寸按 M3 世代 $200 价差结构推为 $949（推断值）。
 P("ipadair_11_m4",  "iPad Air 11\" (M4)",    "iPad", "iPad Air 11-inch (M4)", "官网在售价 From $749（2026-09-15 核）", "2026-03-11", 2026, "在售", "M4", "11\" Liquid Retina LCD", 749, ["foxconn"], PAD_COMP),
 P("ipadair_13_m4",  "iPad Air 13\" (M4)",    "iPad", "iPad Air 13-inch (M4)", "价格按 11 到 13 英寸价差结构推断，待官网单列价核实", "2026-03-11", 2026, "在售", "M4", "13\" Liquid Retina LCD", 949, ["foxconn"], PAD_COMP),
 # 2026-10-26 发布、10-28 预购、11-06 发售（Apple 官方 Newsroom）：A20 Pro 2nm + N1/C2；
 # 8.5" 超视网膜 XDR OLED 1200 尼特、横向 12MP Center Stage、60Hz；$699 Wi-Fi 128GB / $849 蜂窝版。
 P("ipadmini_a20pro","iPad mini (A20 Pro)",   "iPad", "iPad mini (A20 Pro)", "第 8 代大改款；Apple Store 美国 2026-12-30 From $699", "2026-10-26", 2026, "在售", "A20 Pro", "8.5\" 超视网膜 XDR OLED 1200 尼特", 699, ["foxconn"], PAD_COMP),
 P("ipadmini_a17",   "iPad mini (A17 Pro)",   "iPad", "iPad mini (A17 Pro)", "已被 iPad mini (A20 Pro) 取代下架（Apple Store 美国 2026-12-30 核）", "2024-10-15", 2024, "停产", "A17 Pro", "8.3\" LCD", 599, ["foxconn"], PAD_COMP),
 P("ipad_11_a16",    "iPad (A16)",            "iPad", "iPad (11-inch, 2025)", "官网在售价 From $449（2026-09-15 核）；首发价为 $349", "2025-03-04", 2025, "在售", "A16", "11\" Liquid Retina LCD", 449, ["foxconn"], PAD_COMP),
 # ---- Apple Watch ----
 # 2026-09-09 发布。注意：Series 12 与 Ultra 4 搭载的都是 S11 SiP，芯片代次与产品代次不同步（官网规格页确认）。
 P("watch_s12",      "Apple Watch Series 12","Wearable", "Apple Watch Series 12", "2026-09-18 发售（Apple Store 美国 2026-12-30 现价 From $399）", "2026-09-09", 2026, "在售", "S11 SiP", "LTPO3 OLED 全天候视网膜屏 2000 尼特 (LGD)", 399, ["luxshare","quanta","foxconn"],
   ["soc","display_panel","cover_glass","battery","enclosure","speaker","mic","sensor_bio","sensor_motion","pmic","wireless_charging","connectivity"]),
 P("watch_ultra4",   "Apple Watch Ultra 4",  "Wearable", "Apple Watch Ultra 4", "2026-09-18 发售（Apple Store 美国 2026-12-30 现价 From $799）", "2026-09-09", 2026, "在售", "S11 SiP", "LTPO3 OLED 3000 尼特 (LGD)", 799, ["luxshare"],
   ["soc","display_panel","cover_glass","battery","enclosure","speaker","mic","sensor_bio","sensor_motion","pmic","wireless_charging","connectivity"]),
 # 2025-09-09 发布（9/19 发售）。芯片仍为 S10 SiP —— 与 Series 10 同款，代次不同步；
 # 新增睡眠评分与高血压通知、5G RedCap、Ion-X 玻璃抗刮提升 2 倍。官方 Newsroom + 支持页规格确认。
 P("watch_s11",      "Apple Watch Series 11","Wearable", "Apple Watch Series 11", "已被 Series 12 取代下架（2026-09 核）", "2025-09-09", 2025, "停产", "S10 SiP", "LTPO3 OLED 全天候视网膜屏 2000 尼特 (LGD)", 399, ["luxshare","quanta","foxconn"],
   ["soc","display_panel","cover_glass","battery","enclosure","speaker","mic","sensor_bio","sensor_motion","pmic","wireless_charging","connectivity"]),
 P("watch_s10",      "Apple Watch Series 10","Wearable", "Apple Watch Series 10", "Apple Watch X (发布前传闻名)", "2024-09-09", 2024, "停产", "S10 SiP", "LTPO3 OLED (LGD/JDI)", 399, ["luxshare","quanta","foxconn"],
   ["soc","display_panel","cover_glass","battery","enclosure","speaker","mic","sensor_bio","sensor_motion","pmic","wireless_charging","connectivity"]),
 P("watch_ultra3",   "Apple Watch Ultra 3",  "Wearable", "Apple Watch Ultra 3", "已被 Ultra 4 取代下架（2026-09 核）", "2025-09-09", 2025, "停产", "S? SiP", "OLED (LGD)", 799, ["luxshare"],
   ["soc","display_panel","cover_glass","battery","enclosure","speaker","mic","sensor_bio","sensor_motion","pmic","wireless_charging","connectivity"]),
 P("watch_se3",      "Apple Watch SE (3rd)", "Wearable", "Apple Watch SE (3rd generation)", "", "2025-09-09", 2025, "在售", "S? SiP", "OLED", 249, ["quanta"],
   ["soc","display_panel","battery","enclosure","speaker","mic","sensor_motion","pmic","wireless_charging","connectivity"]),
 # ---- Vision Pro ----
 P("visionpro_m2",   "Apple Vision Pro (M2+R1)","Spatial", "Apple Vision Pro (M2+R1)", "Apple Vision Pro (1st gen)", "2024-02-02", 2024, "停产", "M2+R1", "Micro-OLED (Sony) + AMOLED 外屏(LGD)", 3499, ["luxshare"],
   ["soc","display_panel","cover_glass","cis","lens","dram","nand","pmic","battery","enclosure","speaker","mic","sensor_motion","fpc","pcb","optical_filter"]),
 # 2025-10-15 与 M5 MacBook Pro / iPad Pro 同批发布，10/22 发售；价格维持 $3,499 不变。
 # 渲染像素较上代 +10%、刷新率提升至 120Hz、新增双圈编织头带（官方 Newsroom）。
 P("visionpro_m5",   "Apple Vision Pro (M5)", "Spatial", "Apple Vision Pro (M5)", "Apple Vision Pro (2nd gen)", "2025-10-15", 2025, "在售", "M5+R1", "Micro-OLED + AMOLED 外屏 (LGD)", 3499, ["luxshare"],
   ["soc","display_panel","cover_glass","cis","lens","dram","nand","pmic","battery","enclosure","speaker","mic","sensor_motion","fpc","pcb","optical_filter"]),
 # ---- Audio ----
 # AirPods 5 标准版首次支持主动降噪（此前为 Pro 独占）；官方规格页未列心率传感。
 P("airpods_5",      "AirPods 5",            "Audio", "AirPods 5", "", "2026-09-09", 2026, "在售", "H2", "-", 129, ["luxshare","goertek"],
   ["soc","speaker","mic","battery","pmic","connectivity","enclosure","wireless_charging"]),
 P("airpods_pro3",   "AirPods Pro 3",        "Audio", "AirPods Pro 3", "", "2025-09-09", 2025, "在售", "H2", "-", 249, ["luxshare","goertek"],
   ["soc","speaker","mic","battery","pmic","connectivity","enclosure","wireless_charging","uwb"]),
 P("airpods_4",      "AirPods 4",            "Audio", "AirPods 4", "Apple Store 美国 2026-12-30 AirPods 分类仅列 AirPods Pro 3 / AirPods 5 / AirPods Max 2", "2024-09-09", 2024, "停产", "H2", "-", 129, ["luxshare","goertek"],
   ["soc","speaker","mic","battery","pmic","connectivity","enclosure","wireless_charging"]),
 P("airpodsmax_usbc","AirPods Max (USB-C)",  "Audio", "AirPods Max (USB-C)", "已被 AirPods Max 2 取代下架（Apple Store 美国 2026-12-30 核）", "2024-09-09", 2024, "停产", "-", "-", 549, ["luxshare","goertek"],
   ["speaker","enclosure","battery","pmic","connectivity"]),
 # 2026-03-16 发布、03-25 预购、4 月初发售（Apple 官方 Newsroom）：H2 芯片、ANC 提升 1.5 倍、
 # 自适应音频/对话感知/语音突显、USB-C 24-bit/48kHz 无损音频；$549。
 P("airpodsmax_2",   "AirPods Max 2",        "Audio", "AirPods Max 2", "H2 芯片；Apple Store 美国 $549", "2026-03-16", 2026, "在售", "H2", "-", 549, ["luxshare","goertek"], AIRPODS_MAX_COMP),
 # ---- Home（与 Apple Store「Home」分类对齐：HomeView / Apple TV / HomePod）----
 # 代工归属来自 2026-10 经济日报/证券日报、《财经》、格隆汇援引产业链消息，苹果未官宣；
 # 故 ASSEMBLED_BY 边单独标注 home_2026_media 来源，不从属于 Apple Supplier List 实证。
 P("homeview_desktop","Apple HomeView (桌面版)","Home", "Apple HomeView (Tabletop)", "型号 A3218；7\" Liquid Retina IPS 1088×1088、A18、12MP Center Stage、双全频+下射低音+双被动辐射器；桌面版/壁挂版同价 $299；欧盟及中国大陆暂不销售；组装据产业链报道为比亚迪电子等，未官宣", "2026-10-13", 2026, "在售", "A18", "7\" Liquid Retina IPS 1088×1088 500 尼特", 299, ["byd_e","luxshare"], HOME_HUB_COMP, ["home_2026_media"]),
 P("homeview_wall",  "Apple HomeView (壁挂版)","Home", "Apple HomeView (Wall-mounted)", "型号 A3300；7\" Liquid Retina IPS、A18、双全频扬声器；支持 USB-C/交流/PoE（施耐德 Home 支架另购）；$299；组装据产业链报道为比亚迪电子等，未官宣", "2026-10-13", 2026, "在售", "A18", "7\" Liquid Retina IPS 1088×1088 500 尼特", 299, ["byd_e","luxshare"], HOME_HUB_COMP, ["home_2026_media"]),
 P("appletv_4k_4",   "Apple TV 4K (第 4 代)",  "Home", "Apple TV 4K (4th generation)", "A19（新增 AV1 解码器）、首次内置远场三麦克风、Wi-Fi 7/Thread、Home Hub；可配 4 台 HomePod 组成四扬声器环绕；$299；组装据产业链报道为立讯精密等，未官宣", "2026-10-13", 2026, "在售", "A19", "-", 299, ["luxshare","byd_e"], TV_BOX_COMP, ["home_2026_media"]),
 P("homepod_mini_2", "HomePod mini 2",        "Home", "HomePod mini 2", "S10 芯片、Sound Glow 灯效、Wi-Fi 6E/Thread/UWB、5 色；$149（国行 ¥1099）；组装/声学据产业链报道为歌尔股份与立讯精密，未官宣", "2026-10-13", 2026, "在售", "S10", "-", 149, ["goertek","luxshare"], SPEAKER_COMP, ["home_2026_media"]),
 P("homepod_2",      "HomePod (2nd gen)",     "Home", "HomePod (2nd generation)", "Apple Store 美国 2026-12-30 现价 $349", "2023-01-18", 2023, "在售", "S5", "-", 349, ["luxshare","goertek"], SPEAKER_COMP),
 P("homepod_mini",   "HomePod mini",          "Home", "HomePod mini", "已被 HomePod mini 2 取代下架（Apple Store 美国 2026-12-30 核）", "2020-10-13", 2020, "停产", "S5", "-", 99, ["luxshare"], SPEAKER_COMP),
]

# ===========================================================================
# 1) CSV FILES
# ===========================================================================
def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in rows:
            w.writerow(r)

# products
write_csv(os.path.join(NEO, "products.csv"),
          ["product_id:ID(Product)", "name", "product_line", "english_name", "alias",
           "release_date", "release_year:int", "status", "soc", "display", "price_usd:int", ":LABEL"],
          [[p["id"], p["name"], p["product_line"], p["english_name"], p["alias"],
            p["release_date"], p["release_year"], p["status"], p["soc"], p["display"], p["price_usd"], "Product"] for p in PRODUCTS])

# components
write_csv(os.path.join(NEO, "components.csv"),
          ["component_id:ID(Component)", "name", "english_name", "category", "subcategory", ":LABEL"],
          [[cid, c["name"], c["english_name"], c["category"], c["subcategory"], "Component"] for cid, c in COMPONENTS.items()])

# suppliers
write_csv(os.path.join(NEO, "suppliers.csv"),
          ["supplier_id:ID(Supplier)", "name", "english_name", "short_name", "country", "region", "category", "tier:int", ":LABEL"],
          [[sid, s["name"], s["english_name"], s["short_name"], s["country"], s["region"], s["category"], s["tier"], "Supplier"] for sid, s in SUPPLIERS.items()])

# relationships: product -[:USES_COMPONENT]-> component
rel_pc = []
for p in PRODUCTS:
    for cid in p["components"]:
        rel_pc.append([p["id"], cid, "USES_COMPONENT", ";".join(SRC_BOM)])
write_csv(os.path.join(NEO, "rel_product_component.csv"),
          [":START_ID(Product)", ":END_ID(Component)", ":TYPE", "source"], rel_pc)

# relationships: component -[:SUPPLIED_BY]-> supplier
rel_cs = []
for cid, sups in COMP_SUP.items():
    src = ";".join(COMP_SOURCE.get(cid, []))
    for sid, share, note in sups:
        rel_cs.append([cid, sid, "SUPPLIED_BY", ("" if share is None else str(share)), (note or ""), src])
write_csv(os.path.join(NEO, "rel_component_supplier.csv"),
          [":START_ID(Component)", ":END_ID(Supplier)", ":TYPE", "share", "note", "source"], rel_cs)

# relationships: product -[:ASSEMBLED_BY]-> supplier
rel_pa = []
for p in PRODUCTS:
    asrc = ASSEMBLY_SOURCE.get(p["id"], SRC_ASSEMBLY)
    for sid in p["assembly"]:
        rel_pa.append([p["id"], sid, "ASSEMBLED_BY", ";".join(asrc)])
write_csv(os.path.join(NEO, "rel_product_assembly.csv"),
          [":START_ID(Product)", ":END_ID(Supplier)", ":TYPE", "source"], rel_pa)

# ---- 生产基地（ProductionBase）CSV + 关系 ----
# 产品线虚拟节点（与图引擎的 Line 节点对应），供 Neo4j 导入 manufactured_at 边
BASE_LINES = ["iPhone", "Mac", "iPad", "Wearable", "Spatial", "Audio", "Home"]
write_csv(os.path.join(NEO, "product_lines.csv"),
          ["line_id:ID(ProductLine)", "name", ":LABEL"],
          [[ln, ln, "ProductLine"] for ln in BASE_LINES])

write_csv(os.path.join(NEO, "bases.csv"),
          ["base_id:ID(ProductionBase)", "name", "city", "province", "country",
           "operator", "products", "role", "confidence", ":LABEL"],
          [[b["id"], b["name"], b["city"], b["province"], b["country"],
            b["operator"], ";".join(b["products"]), b["role"], b["confidence"], "ProductionBase"]
           for b in PRODUCTION_BASES])

# ProductionBase -[MANUFACTURED_AT]-> ProductLine（去重：每个 (base, line) 一条）
rel_bl, seen_bl = [], set()
for b in PRODUCTION_BASES:
    src = ";".join(b["sources"])
    for ln in b["products"]:
        if (b["id"], ln) in seen_bl:
            continue
        seen_bl.add((b["id"], ln))
        rel_bl.append([b["id"], ln, "MANUFACTURED_AT", src])
write_csv(os.path.join(NEO, "rel_base_line.csv"),
          [":START_ID(ProductionBase)", ":END_ID(ProductLine)", ":TYPE", "source"], rel_bl)

# ProductionBase -[OPERATED_BY]-> Supplier（代工主体）
rel_bs = []
for b in PRODUCTION_BASES:
    rel_bs.append([b["id"], b["operator"], "OPERATED_BY", ";".join(b["sources"])])
write_csv(os.path.join(NEO, "rel_base_supplier.csv"),
          [":START_ID(ProductionBase)", ":END_ID(Supplier)", ":TYPE", "source"], rel_bs)

print("CSV files written:", len(PRODUCTS), "products,", len(COMPONENTS), "components,", len(SUPPLIERS), "suppliers,", len(PRODUCTION_BASES), "bases")
print("Edges -> product_component:", len(rel_pc), "component_supplier:", len(rel_cs), "product_assembly:", len(rel_pa),
      "| base_line:", len(rel_bl), "base_supplier:", len(rel_bs))

# ===========================================================================
# 2) JSON GRAPH
# ===========================================================================
DATA_DICT = {
 "Product": [
   {"field": "product_id", "desc": "节点唯一 ID（图数据库主键）", "obtainable": "内部生成，稳定唯一"},
   {"field": "name", "desc": "官方型号全称（节点名称，如 iPhone 17 Pro）", "obtainable": "苹果官方发布名称，公开可得"},
   {"field": "product_line", "desc": "产品线大类（iPhone/Mac/iPad/Wearable/Spatial/Audio/Home，与 Apple Store 分类对齐）", "obtainable": "苹果产品分类，公开可得"},
   {"field": "english_name", "desc": "英文名称", "obtainable": "苹果全球统一命名，公开可得"},
   {"field": "alias", "desc": "别名/内部代号（如 iPhone 17 Slim、Apple Watch X）", "obtainable": "发布前代号或别称，部分公开可得，无则空"},
   {"field": "release_date", "desc": "发布时间（发布/发售日期，ISO 格式；未确认者标注年份）", "obtainable": "发布会与发售日期公开可得"},
   {"field": "release_year", "desc": "发布年份（便于按年聚合）", "obtainable": "由发布时间派生"},
   {"field": "status", "desc": "在售 / 停产 / 传闻未发布", "obtainable": "苹果在售列表，公开可得"},
   {"field": "soc", "desc": "主芯片型号（A/M 系列）", "obtainable": "苹果芯片命名，公开可得"},
   {"field": "display", "desc": "显示规格摘要", "obtainable": "规格公开，供应商为定性"},
   {"field": "price_usd", "desc": "起售价（美元）", "obtainable": "苹果全球定价，公开可得"},
 ],
 "Component": [
   {"field": "component_id", "desc": "节点唯一 ID", "obtainable": "内部生成"},
   {"field": "name", "desc": "中文全称（节点名称）", "obtainable": "BOM 拆解命名，公开可得"},
   {"field": "english_name", "desc": "英文名称", "obtainable": "行业通用英文术语，公开可得"},
   {"field": "category", "desc": "零部件大类", "obtainable": "按功能分类，可定义"},
   {"field": "subcategory", "desc": "子类/规格说明", "obtainable": "BOM 拆解，公开可得"},
 ],
 "Supplier": [
   {"field": "supplier_id", "desc": "节点唯一 ID", "obtainable": "内部生成"},
   {"field": "name", "desc": "全称（法定注册名，节点名称）", "obtainable": "公司注册信息，公开可得"},
   {"field": "english_name", "desc": "英文名称", "obtainable": "公司官方英文名，公开可得"},
   {"field": "short_name", "desc": "简称/股票代码/常用缩写（如 TSMC、京东方）", "obtainable": "市场惯用简称，公开可得"},
   {"field": "country", "desc": "总部所在国家/地区", "obtainable": "公开可得"},
   {"field": "region", "desc": "大区（东亚/北美/欧洲）", "obtainable": "由 country 派生"},
   {"field": "category", "desc": "供应类别（代工/显示/存储/半导体…）", "obtainable": "按业务分类，可定义"},
   {"field": "tier", "desc": "层级（1=核心/高壁垒，2=次级/可替代）", "obtainable": "依据技术壁垒与可替代性评估"},
 ],
 "ProductionBase": [
   {"field": "base_id", "desc": "节点唯一 ID", "obtainable": "内部生成"},
   {"field": "name", "desc": "基地名称（节点名称，如 郑州富士康科技园）", "obtainable": "公开报道/工商信息，公开可得"},
   {"field": "city", "desc": "所在城市", "obtainable": "公开可得"},
   {"field": "province", "desc": "所在省/邦/州", "obtainable": "公开可得"},
   {"field": "country", "desc": "所在国家/地区", "obtainable": "公开可得"},
   {"field": "operator", "desc": "运营方（代工主体，引用既有 Supplier id）", "obtainable": "苹果供应链名单 + 工厂报道，公开可得"},
   {"field": "products", "desc": "负责的产品线枚举（iPhone/Mac/iPad/Wearable/Spatial/Audio/Home）", "obtainable": "EMS+所在地推断，非官方逐厂清单，见 confidence"},
   {"field": "role", "desc": "该基地在对应产品线中的角色/产能定位", "obtainable": "公开报道整合"},
   {"field": "confidence", "desc": "归属置信度（high/medium/low）", "obtainable": "高=多源强证据；中=单一可靠源或 EMS+地区推断；低=单一弱源或前瞻"},
 ],
 "Relationship": [
   {"field": "USES_COMPONENT", "desc": "Product → Component", "obtainable": "由产品线 BOM 模板套用生成，参照行业拆解分析，非逐型号拆解实证", "source": "每条边附 source 字段，引用 source_registry 中的来源 id 列表"},
   {"field": "SUPPLIED_BY", "desc": "Component → Supplier（含 share/note/source）", "obtainable": "供应链报道，份额仅个别环节量化", "source": "source 继承所属组件，引用 Apple Supplier List / TechInsights / Counterpoint 等"},
   {"field": "ASSEMBLED_BY", "desc": "Product → Supplier（代工，含 source）", "obtainable": "苹果供应链名单，公开可得", "source": "source 引用 Apple Supplier List / Nikkei 等"},
   {"field": "MANUFACTURED_AT", "desc": "ProductLine → ProductionBase（基地生产哪些产品线，含 source/confidence）", "obtainable": "工厂/组装报道整合，Apple 不逐厂披露，属推断", "source": "每条边附 source，引用 BASE_SOURCES 中的来源 id 列表"},
   {"field": "OPERATED_BY", "desc": "ProductionBase → Supplier（代工主体运营基地，含 source）", "obtainable": "苹果供应链名单 + 工厂报道", "source": "source 引用 BASE_SOURCES 中的来源 id 列表"},
   {"field": "source", "desc": "来源溯源：来源注册表(source_registry)中的 id 列表", "obtainable": "公开可引用资料，详见 meta.source_registry"},
 ],
}

SOURCES.update(BASE_SOURCES)   # 合并生产基地来源注册表，使 MANUFACTURED_AT / OPERATED_BY 边可溯源
graph = {
 "meta": {
   "title": "Apple Product Supply Chain Graph (v2)",
   "generated": "2026-12-30",
   "source": "Public supply-chain reports 2024-2026 + Apple 2024 Supplier List (187 core suppliers, ~98% of direct spend) + Apple 官网/Newsroom 2026-03、2026-09、2026-10 官方新闻稿与技术规格页 + Apple Store（美国）2026-12-30 在售型号与起售价",
   "sources_accessed": "2026-12-30",
   "schema": {
     "nodes": ["Product", "Component", "Supplier", "ProductionBase"],
     "relationships": [
       "Product -[USES_COMPONENT]-> Component",
       "Component -[SUPPLIED_BY]-> Supplier",
       "Product -[ASSEMBLED_BY]-> Supplier",
       "ProductLine -[MANUFACTURED_AT]-> ProductionBase",
       "ProductionBase -[OPERATED_BY]-> Supplier"
     ]
   },
   "source_registry": SOURCES,
   "data_dictionary": DATA_DICT
 },
 "nodes": {
   "products": PRODUCTS,
   "components": [{"id": cid, **c} for cid, c in COMPONENTS.items()],
   "suppliers": [{"id": sid, **s} for sid, s in SUPPLIERS.items()],
   "bases": [{"id": b["id"], "name": b["name"], "city": b["city"], "province": b["province"],
              "country": b["country"], "operator": b["operator"], "products": b["products"],
              "role": b["role"], "confidence": b["confidence"], "sources": b["sources"],
              "notes": b.get("notes", "")} for b in PRODUCTION_BASES],
 },
 "edges": {
   "uses_component": [{"from": a, "to": b, "source": s.split(";")} for a, b, _, s in rel_pc],
   "supplied_by": [{"from": a, "to": b, "share": sh, "note": n, "source": src.split(";")} for a, b, _, sh, n, src in [tuple(x) for x in rel_cs]],
   "assembled_by": [{"from": a, "to": b, "source": s.split(";")} for a, b, _, s in rel_pa],
   "manufactured_at": [{"from": ln, "to": bid, "source": s.split(";")} for bid, ln, _, s in rel_bl],
   "operated_by": [{"from": bid, "to": op, "source": s.split(";")} for bid, op, _, s in rel_bs],
 }
}
with open(os.path.join(ROOT, "data", "apple_supply_chain.json"), "w", encoding="utf-8") as f:
    json.dump(graph, f, ensure_ascii=False, indent=2)
print("JSON written.")


print("DONE")
