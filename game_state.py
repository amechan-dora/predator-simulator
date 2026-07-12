"""ゲーム状態管理 - 1試行中に変化するノード状態・フラグ・ログを保持"""

import copy
from typing import Dict


class GameState:
    """ゲーム状態を管理するクラス"""

    def __init__(self, initial_node_types: Dict[str, str]):
        # 初期状態の保存（変更されない）
        self.initial_node_types = copy.deepcopy(initial_node_types)
        # 現在の状態（ゲーム中に変更される）
        self.current_node_types = copy.deepcopy(initial_node_types)
        # 変換ログ
        self.conversion_logs = {}  # node -> log_message
        # プレイヤー位置でのアクションログ
        self.player_action_logs = {}  # node -> [log_messages]
        # 1回限りのイベント発生フラグ
        self.event_flags = {
            'start_cheat_gained': False,       # ゲーム開始時チート獲得
            'start_dice_gained': False,        # ゲーム開始時ダイス獲得
            'bonus_super_cheat_gained': False, # ボーナス大量チート獲得
        }

        # 1ゲーム中のアイテム獲得制限フラグ
        self.item_acquired_flags = {
            'cheat_item': False,  # チートアイテム獲得済み
            'dice_item': False,   # ダイスアイテム獲得済み
        }

        # ショップ・チェックポイント到達履歴（1回限りイベント用）
        self.visited_shops = set()
        self.visited_checkpoints = set()

        # 詳細分析用データ収集
        self.detailed_analysis_data = []  # (step, battle_count, cleared)のタプルのリスト

    def can_acquire_item(self, item_type: str) -> bool:
        """指定アイテムを獲得可能かチェック"""
        return not self.item_acquired_flags.get(item_type, False)

    def acquire_item(self, item_type: str):
        """アイテム獲得フラグを設定"""
        self.item_acquired_flags[item_type] = True

    def convert_node(self, target_node: str, new_type: str, player_position: str, conversion_source: str):
        """ノードを変換し、ログを記録（player_action_logs は呼び出し元で管理）"""
        old_type = self.current_node_types.get(target_node, 'unknown')
        self.current_node_types[target_node] = new_type

        # 変換先ノードにログを記録
        self.conversion_logs[target_node] = f"{old_type}→{new_type}"

    def add_action_log(self, node: str, log_message: str):
        """アクションログを追加"""
        if node not in self.player_action_logs:
            self.player_action_logs[node] = []
        self.player_action_logs[node].append(log_message)

    def get_node_type(self, node: str) -> str:
        """現在のノードタイプを取得"""
        return self.current_node_types.get(node, 'battle')

    def get_initial_node_type(self, node: str) -> str:
        """初期ノードタイプを取得"""
        return self.initial_node_types.get(node, 'battle')

    def create_final_snapshot(self) -> Dict:
        """最終状態のスナップショットを作成（退避保存用）"""
        return {
            'initial_node_types': copy.deepcopy(self.initial_node_types),
            'final_node_types': copy.deepcopy(self.current_node_types),
            'conversion_logs': copy.deepcopy(self.conversion_logs),
            'player_action_logs': copy.deepcopy(self.player_action_logs),
            'event_flags': copy.deepcopy(self.event_flags),
            'item_acquired_flags': copy.deepcopy(self.item_acquired_flags),
        }
