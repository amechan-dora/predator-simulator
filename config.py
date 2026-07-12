"""ゲーム設定定数 - 双六マップ・ノードタイプ・イベント確率・分析設定の一括管理"""


class GameConfig:
    """ゲーム設定の定数クラス"""

    # 基本設定
    START_VALUE = 3
    GOAL_VALUE = 1
    CHECKPOINT_VALUE = 0

    # 特殊操作設定
    INITIAL_DICE_REROLLS = 2
    INITIAL_CHEAT_COUNT = 1
    IMPROVEMENT_THRESHOLD = 1.0

    # エリア別最大通過可能マス数（マップ構造から）
    AREA2_MAX_CONVERTIBLE = 11
    AREA3_MAX_CONVERTIBLE = 4

    # ノードタイプ確率分布
    NODE_TYPE_CONFIGS = {
        'battle': {
            'probabilities': [0.8, 0.12, 0.08],
            'values': [1, 2, 3],
            'expected_value': 1.28
        },
        'w_battle': {
            'probabilities': [1.0],
            'values': [1],
            'expected_value': 1.0
        },
        'seiei': {
            'probabilities': [1.0],
            'values': [1],
            'expected_value': 1.0
        },
        'warm_event': {
            'probabilities': [0.7, 0.3],
            'values': [1, 0],
            'expected_value': 0.7
        },
        'event': {
            'probabilities': [0.5, 0.5],
            'values': [1, 0],
            'expected_value': 0.5
        },
        'bonus': {
            'probabilities': [0.4, 0.6],
            'values': [1, 0],
            'expected_value': 0.4
        },
        'shop': {
            'probabilities': [1.0],
            'values': [0],
            'expected_value': 0.0
        },
        'challenge': {
            'probabilities': [1.0],
            'values': [0],
            'expected_value': 0.0
        },
        'void': {
            'probabilities': [1.0],
            'values': [0],
            'expected_value': 0.0
        }
    }

    # エリア別ノードタイプ配置設定
    AREA_NODE_TYPE_RANGES = {
        1: {
            'battle': (2, 4),
            'w_battle': (0, 1),
            'seiei': (1, 1),
            'warm_event': (0, 1),
            'event': (1, 5),
            'bonus': (0, 1),
            'shop': (1, 1),
            'challenge': (0, 1),
            'void': (0, 0)
        },
        2: {
            'battle': (4, 6),
            'w_battle': (2, 3),
            'seiei': (2, 4),
            'warm_event': (2, 3),
            'event': (1, 5),
            'bonus': (2, 3),
            'shop': (2, 3),
            'challenge': (1, 2),
            'void': (0, 0)
        },
        3: {
            'battle': (0, 0),
            'w_battle': (1, 1),
            'seiei': (1, 1),
            'warm_event': (1, 1),
            'event': (0, 0),
            'bonus': (1, 1),
            'shop': (1, 1),
            'challenge': (1, 1),
            'void': (0, 0)
        }
    }

    # マップIDとマス数の対応定義
    NODE_TO_STEP_MAPPING = {
        # スタートノード
        "S": 1,

        # エリア1（9マス）
        "A0_1": 3, "A1_1": 2, "A2_1": 3, "A3_1": 2,
        "A0_2": 5, "A1_2": 4, "A2_2": 5, "A3_2": 4, "A4_2": 5,
        "A0_3": 7, "A1_3": 6, "A2_3": 7, "A3_3": 6, "A4_3": 7,
                   "A1_4": 8,            "A3_4": 8,
                               "AG": 9,  # エリア1ゴール

        # エリア2（13マス）
                                 "BT": 10,  # エリア2チェックポイント
        "B1_1": 12, "B2_1": 11, "B3_1": 12, "B4_1": 11, "B5_1": 12, "B6_1": 13,
        "B1_2": 14, "B2_2": 13, "B3_2": 14, "B4_2": 13, "B5_2": 14, "B6_2": 15,
        "B1_3": 16, "B2_3": 15, "B3_3": 16, "B4_3": 15, "B5_3": 16, "B6_3": 17,
        "B1_4": 18, "B2_4": 17, "B3_4": 18, "B4_4": 17, "B5_4": 18, "B6_4": 19,
        "B1_5": 20, "B2_5": 19, "B3_5": 20, "B4_5": 19, "B5_5": 20, "B6_5": 21,
                    "B2_6": 21,             "B4_6": 21,
                                  "BG": 22,  # エリア2ゴール

        # エリア3（4マス）
                      "CT": 23,  # エリア3チェックポイント
        "C1_1": 24, "C2_1": 25, "C3_1": 24,
        "C1_2": 26, "C2_2": 27, "C3_2": 26,
                      "CG": 28   # 最終ゴール
    }

    # 時間設定
    TIME_PER_NODE_SECONDS = 30  # 1ノード踏破に掛かる時間（秒）

    # 固定クリア閾値
    FIXED_THRESHOLD = 40

    # 足切りルール：[(マス目, 最低バトル数), ...]
    CUTOFF_RULES = [
        (4, 8),
        (14, 20),
    ]

    # ダイス成功率
    REGULAR_DICE_SUCCESS_RATE = 3/10    # 規定ダイス成功率（各マスでの自動ダイス）
    REROLL_DICE_SUCCESS_RATE = 1/5      # 振り直しダイス成功率（プレイヤーが使用）

    # イベント発生確率
    START_EVENT_RATE = 0.1              # ゲーム開始時アイテム獲得率
    SHOP_ITEM_RATE = 0.1                # ショップアイテム獲得率
    CHECKPOINT_ITEM_RATE = 0.1          # チェックポイントアイテム獲得率
    BONUS_NORMAL_RATE = 0.15            # ボーナス通常イベント率
    BONUS_SUPER_RATE = 0.01             # ボーナス超レアイベント率

    # 変換対象の距離制限
    MAX_CONVERSION_DISTANCE = 4         # ダイス・チート変換の最大距離制限

    # アイテム獲得量
    DICE_ITEM_GAIN = 4                  # ダイスアイテムの獲得量
    CHEAT_ITEM_GAIN = 1                 # チートアイテムの獲得量
    SUPER_CHEAT_GAIN = 10               # 超レアチート獲得量

    # 特別ノード定数
    START_NODE = "S"
    GOAL_NODES = ["AG", "BG", "CG"]
    CHECKPOINT_NODES = ["BT", "CT"]

    # 分析設定
    MAX_STEP_FOR_ANALYSIS = 30          # 分析対象の最大マス数
    MAX_BATTLE_FOR_ANALYSIS = 45        # 分析対象の最大戦闘回数
