"""マップ構築 - エリア別パターン選択・初期ノードタイプ割当"""

import random
from typing import Dict, List, Tuple

from config import GameConfig


class MapGraphMixin:
    """マップグラフの生成と初期ノードタイプ割当に関するMixin"""

    def _build_area_nodes_map(self) -> Dict[int, List[str]]:
        """エリア別ノードリストを事前計算"""
        return {
            1: [node for node in self.graph.keys()
                if node.startswith('A') and node not in self.goal_nodes],
            2: [node for node in self.graph.keys()
                if node.startswith('B') and node not in ['BT', 'BG']],
            3: [node for node in self.graph.keys()
                if node.startswith('C') and node not in ['CT', 'CG']]
        }

    def _create_random_map_graph(self) -> Tuple[Dict[str, List[str]], Dict[str, str]]:
        """ランダムにマップパターンを選択してグラフを作成"""
        # エリア1のマップパターンを選択
        area1_patterns = self._get_area1_map_patterns()
        selected_area1 = random.choice(list(area1_patterns.keys()))

        # エリア2のマップパターンを選択
        area2_patterns = self._get_area2_map_patterns()
        selected_area2 = random.choice(list(area2_patterns.keys()))

        # エリア3は固定
        area3_pattern = "fixed"

        # 選択されたパターンでグラフを構築
        graph = {}

        # エリア1
        graph.update(area1_patterns[selected_area1])

        # エリア2
        graph.update(area2_patterns[selected_area2])

        # エリア3（固定）
        area3_connections = self._get_area3_fixed_pattern()
        graph.update(area3_connections)

        # 終端ノード
        graph["CG"] = []

        # マップ情報を記録
        map_info = {
            "area1_pattern": selected_area1,
            "area2_pattern": selected_area2,
            "area3_pattern": area3_pattern
        }

        return graph, map_info

    def _get_area1_map_patterns(self) -> Dict[str, Dict[str, List[str]]]:
        """エリア1のマップパターン定義"""
        patterns = {
            "original": {
                "S": ["A1_1", "A2_1", "A3_1"],
                "A1_1": ["A1_2", "A2_1"],
                "A2_1": ["A1_2", "A2_2", "A3_2"],
                "A3_1": ["A2_1", "A3_2"],
                "A1_2": ["A1_3", "A2_2"],
                "A2_2": ["A1_3", "A2_3", "A3_3"],
                "A3_2": ["A2_2", "A3_3"],
                "A1_3": ["A1_4", "A2_3"],
                "A2_3": ["A1_4", "A3_4", "AG"],
                "A3_3": ["A2_3", "A3_4"],
                "A1_4": ["AG"],
                "A3_4": ["AG"]
            },
            "pattern2": {
                "S": ["A1_1", "A2_1", "A3_1"],
                "A1_1": ["A1_2", "A2_1"],
                "A2_1": ["A1_2", "A3_2"],
                "A3_1": ["A2_1", "A3_2"],
                "A1_2": ["A1_3"],
                "A3_2": ["A3_3", "A4_2"],
                "A4_2": ["A3_3"],
                "A1_3": ["A1_4", "A2_3"],
                "A2_3": ["A1_4", "A3_4", "AG"],
                "A3_3": ["A2_3", "A3_4"],
                "A1_4": ["AG"],
                "A3_4": ["AG"]
            },
            "pattern3": {
                "S": ["A1_1", "A2_1"],
                "A1_1": ["A1_2", "A2_1"],
                "A2_1": ["A1_2", "A2_2", "A3_2"],
                "A0_2": ["A0_3"],
                "A1_2": ["A0_2", "A2_2"],
                "A2_2": ["A2_3", "A3_3"],
                "A3_2": ["A2_2", "A3_3"],
                "A0_3": ["A1_4"],
                "A2_3": ["A1_4", "AG"],
                "A3_3": ["A2_3"],
                "A1_4": ["AG"]
            },
            "pattern4": {
                "S": ["A1_1", "A3_1"],
                "A0_1": ["A1_2"],
                "A1_1": ["A0_1", "A1_2"],
                "A3_1": ["A3_2"],
                "A1_2": ["A1_3", "A2_2"],
                "A2_2": ["A1_3", "A3_3"],
                "A3_2": ["A2_2", "A3_3"],
                "A1_3": ["A1_4"],
                "A3_3": ["A3_4", "A4_3"],
                "A4_3": ["A3_4"],
                "A1_4": ["AG"],
                "A3_4": ["AG"]
            },
            "pattern5": {
                "S": ["A1_1", "A2_1", "A3_1"],
                "A1_1": ["A2_1"],
                "A2_1": ["A2_2", "A3_2"],
                "A3_1": ["A2_1", "A3_2"],
                "A2_2": ["A2_3", "A3_3"],
                "A3_2": ["A2_2", "A3_3", "A4_2"],
                "A4_2": ["A3_3"],
                "A2_3": ["A1_4", "A3_4", "AG"],
                "A3_3": ["A2_3", "A3_4"],
                "A1_4": ["AG"],
                "A3_4": ["AG"]
            },
            "pattern6": {
                "S": ["A1_1", "A2_1"],
                "A0_1": ["A1_2"],
                "A1_1": ["A0_1", "A1_2", "A2_1"],
                "A2_1": ["A1_2", "A2_2"],
                "A1_2": ["A1_3", "A2_2"],
                "A2_2": ["A1_3", "A2_3"],
                "A1_3": ["A1_4", "A2_3"],
                "A2_3": ["A1_4", "A3_4", "AG"],
                "A1_4": ["AG"],
                "A3_4": ["AG"]
            }
        }
        return patterns

    def _get_area2_map_patterns(self) -> Dict[str, Dict[str, List[str]]]:
        """エリア2のマップパターン定義"""
        patterns = {
            "original": {
                "AG": ["BT"],
                "BT": ["B2_1", "B3_1", "B4_1"],
                "B1_1": ["B1_2", "B2_2"],
                "B2_1": ["B1_1", "B2_2", "B3_1"],
                "B3_1": ["B2_2", "B3_2", "B4_2"],
                "B4_1": ["B3_1", "B4_2", "B5_1"],
                "B5_1": ["B4_2", "B5_2"],
                "B1_2": ["B1_3", "B2_3"],
                "B2_2": ["B1_2", "B2_3", "B3_2"],
                "B3_2": ["B2_3", "B3_3", "B4_3"],
                "B4_2": ["B3_2", "B4_3", "B5_2"],
                "B5_2": ["B4_3", "B5_3"],
                "B1_3": ["B1_4", "B2_4"],
                "B2_3": ["B1_3", "B2_4", "B3_3"],
                "B3_3": ["B2_4", "B3_4", "B4_4"],
                "B4_3": ["B3_3", "B4_4", "B5_3"],
                "B5_3": ["B4_4", "B5_4"],
                "B1_4": ["B1_5", "B2_5"],
                "B2_4": ["B1_4", "B2_5", "B3_4"],
                "B3_4": ["B2_5", "B3_5", "B4_5"],
                "B4_4": ["B3_4", "B4_5", "B5_4"],
                "B5_4": ["B4_5", "B5_5"],
                "B1_5": ["B2_6"],
                "B2_5": ["B1_5", "B2_6", "B3_5"],
                "B3_5": ["B2_6", "B4_6", "BG"],
                "B4_5": ["B3_5", "B4_6", "B5_5"],
                "B5_5": ["B4_6"],
                "B2_6": ["BG"],
                "B4_6": ["BG"]
            },
            "pattern2": {
                "AG": ["BT"],
                "BT": ["B2_1", "B4_1"],
                "B1_1": ["B1_2", "B2_2"],
                "B2_1": ["B1_1", "B2_2"],
                "B4_1": ["B4_2", "B5_1"],
                "B5_1": ["B4_2", "B5_2"],
                "B1_2": ["B2_3"],
                "B2_2": ["B1_2", "B2_3", "B3_2"],
                "B3_2": ["B2_3", "B3_3", "B4_3"],
                "B4_2": ["B3_2", "B4_3", "B5_2"],
                "B5_2": ["B4_3"],
                "B2_3": ["B2_4", "B3_3"],
                "B3_3": ["B2_4", "B3_4", "B4_4"],
                "B4_3": ["B3_3", "B4_4"],
                "B1_4": ["B1_5", "B2_5"],
                "B2_4": ["B1_4", "B2_5", "B3_4"],
                "B3_4": ["B2_5", "B4_5"],
                "B4_4": ["B3_4", "B4_5", "B5_4"],
                "B5_4": ["B4_5", "B5_5"],
                "B1_5": ["B2_6"],
                "B2_5": ["B1_5", "B2_6"],
                "B4_5": ["B4_6", "B5_5"],
                "B5_5": ["B4_6"],
                "B2_6": ["BG"],
                "B4_6": ["BG"]
            },
            "pattern3": {
                "AG": ["BT"],
                "BT": ["B2_1", "B3_1", "B4_1"],
                "B1_1": ["B1_2", "B2_2"],
                "B2_1": ["B1_1", "B2_2", "B3_1"],
                "B3_1": ["B2_2", "B3_2", "B4_2"],
                "B4_1": ["B3_1", "B4_2"],
                "B1_2": ["B1_3", "B2_3"],
                "B2_2": ["B1_2", "B2_3", "B3_2"],
                "B3_2": ["B2_3", "B3_3", "B4_3"],
                "B4_2": ["B3_2", "B4_3"],
                "B1_3": ["B2_4"],
                "B2_3": ["B1_3", "B2_4", "B3_3"],
                "B3_3": ["B2_4", "B3_4", "B4_4"],
                "B4_3": ["B3_3", "B4_4", "B5_3"],
                "B5_3": ["B4_4", "B5_4"],
                "B2_4": ["B2_5", "B3_4"],
                "B3_4": ["B2_5", "B3_5", "B4_5"],
                "B4_4": ["B3_4", "B4_5", "B5_4"],
                "B5_4": ["B4_5", "B5_5"],
                "B2_5": ["B2_6", "B3_5"],
                "B3_5": ["B2_6", "B4_6", "BG"],
                "B4_5": ["B3_5", "B4_6", "B5_5"],
                "B5_5": ["B4_6"],
                "B2_6": ["BG"],
                "B4_6": ["BG"]
            },
            "pattern4": {
                "AG": ["BT"],
                "BT": ["B2_1", "B3_1", "B4_1"],
                "B2_1": ["B2_2", "B3_1"],
                "B3_1": ["B2_2", "B3_2", "B4_2"],
                "B4_1": ["B3_1", "B4_2"],
                "B1_2": ["B1_3", "B2_3"],
                "B2_2": ["B1_2", "B2_3", "B3_2"],
                "B3_2": ["B2_3", "B4_3"],
                "B4_2": ["B3_2", "B4_3", "B5_2"],
                "B5_2": ["B4_3", "B5_3"],
                "B1_3": ["B1_4", "B2_4"],
                "B2_3": ["B1_3", "B2_4"],
                "B4_3": ["B4_4", "B5_3"],
                "B5_3": ["B4_4", "B5_4"],
                "B1_4": ["B2_5"],
                "B2_4": ["B1_4", "B2_5", "B3_4"],
                "B3_4": ["B2_5", "B3_5", "B4_5"],
                "B4_4": ["B3_4", "B4_5", "B5_4"],
                "B5_4": ["B4_5"],
                "B2_5": ["B2_6", "B3_5"],
                "B3_5": ["B2_6", "B4_6", "BG"],
                "B4_5": ["B3_5", "B4_6"],
                "B2_6": ["BG"],
                "B4_6": ["BG"]
            },
            "pattern5": {
                "AG": ["BT"],
                "BT": ["B2_1", "B3_1", "B4_1"],
                "B2_1": ["B2_2", "B3_1"],
                "B3_1": ["B2_2", "B3_2"],
                "B4_1": ["B3_1", "B5_1"],
                "B5_1": ["B5_2", "B6_2"],
                "B6_2": ["B5_2", "B6_3"],
                "B2_2": ["B2_3", "B3_2"],
                "B3_2": ["B2_3", "B4_3"],
                "B5_2": ["B4_3", "B5_3", "B6_3"],
                "B6_3": ["B5_3", "B6_4"],
                "B2_3": ["B2_4"],
                "B4_3": ["B4_4", "B5_3"],
                "B5_3": ["B4_4", "B5_4", "B6_4"],
                "B6_4": ["B5_4", "B6_5"],
                "B2_4": ["B2_5", "B3_4"],
                "B3_4": ["B2_5", "B3_5"],
                "B4_4": ["B3_4", "B5_4"],
                "B5_4": ["B5_5", "B6_5"],
                "B6_5": ["B5_5"],
                "B2_5": ["B2_6", "B3_5"],
                "B3_5": ["B2_6", "B4_6", "BG"],
                "B5_5": ["B4_6"],
                "B2_6": ["BG"],
                "B4_6": ["BG"]
            },
            "pattern6": {
                "AG": ["BT"],
                "BT": ["B2_1", "B3_1", "B4_1"],
                "B2_1": ["B2_2", "B3_1"],
                "B3_1": ["B2_2", "B3_2", "B4_2"],
                "B4_1": ["B3_1", "B4_2", "B5_1"],
                "B5_1": ["B4_2", "B5_2"],
                "B2_2": ["B2_3", "B3_2"],
                "B3_2": ["B2_3", "B3_3", "B4_3"],
                "B4_2": ["B3_2", "B4_3", "B5_2"],
                "B5_2": ["B4_3", "B5_3", "B6_3"],
                "B6_3": ["B5_3", "B6_4"],
                "B2_3": ["B2_4", "B3_3"],
                "B3_3": ["B2_4", "B3_4", "B4_4"],
                "B4_3": ["B3_3", "B4_4", "B5_3"],
                "B5_3": ["B4_4", "B5_4", "B6_4"],
                "B6_4": ["B5_4", "B6_5"],
                "B2_4": ["B3_4"],
                "B3_4": ["B3_5", "B4_5"],
                "B4_4": ["B3_4", "B4_5", "B5_4"],
                "B5_4": ["B4_5", "B5_5", "B6_5"],
                "B6_5": ["B5_5", "B6_6"],
                "B3_5": ["B4_6"],
                "B4_5": ["B3_5", "B4_6", "B5_5"],
                "B5_5": ["B4_6", "B6_6", "BG"],
                "B6_6": ["BG"],
                "B4_6": ["BG"]
            }
        }
        return patterns

    def _get_area3_fixed_pattern(self) -> Dict[str, List[str]]:
        """エリア3の固定パターン"""
        return {
            "BG": ["CT"],
            "CT": ["C1_1", "C2_1", "C3_1"],
            "C1_1": ["C1_2", "C2_1"],
            "C2_1": ["C1_2", "C2_2", "C3_2"],
            "C3_1": ["C2_1", "C3_2"],
            "C1_2": ["C2_2"],
            "C2_2": ["CG"],
            "C3_2": ["C2_2"]
        }

    def _get_area_nodes(self, area: int) -> List[str]:
        """指定エリアの通常ノード（S, G, Tを除く）を取得（事前計算済みを使用）"""
        return self.area_nodes.get(area, [])

    def _assign_area_node_types(self, area: int) -> Dict[str, str]:
        """指定エリアのノードタイプを範囲指定からランダムに割り当て（新しい辞書を返す）"""
        area_nodes = self._get_area_nodes(area)
        area_node_types = {}

        if area not in GameConfig.AREA_NODE_TYPE_RANGES:
            # デフォルト設定（全てbattle）
            for node in area_nodes:
                area_node_types[node] = 'battle'
            return area_node_types

        ranges_config = GameConfig.AREA_NODE_TYPE_RANGES[area].copy()

        # エリア3の特別処理：C2_2を固定でshopに設定
        if area == 3 and "C2_2" in area_nodes:
            area_node_types["C2_2"] = 'shop'
            # C2_2をノードリストから除外
            area_nodes = [node for node in area_nodes if node != "C2_2"]
            # shopの下限・上限を1減らす（すでに1個使用済み）
            if 'shop' in ranges_config:
                shop_min, shop_max = ranges_config['shop']
                ranges_config['shop'] = (max(0, shop_min - 1), max(0, shop_max - 1))

        # 実際のノード数
        actual_nodes = len(area_nodes)

        # ランダム配置を実行
        final_allocation = self._generate_random_allocation(ranges_config, actual_nodes, area)

        # ノードタイプのリストを作成
        node_types_list = []
        for node_type, count in final_allocation.items():
            if count > 0:
                node_types_list.extend([node_type] * count)

        # リストをシャッフル
        random.shuffle(node_types_list)

        # ノードに割り当て
        for i, node in enumerate(area_nodes):
            if i < len(node_types_list):
                area_node_types[node] = node_types_list[i]
            else:
                # リストが足りない場合はbattleで埋める
                area_node_types[node] = 'battle'

        return area_node_types

    def _generate_random_allocation(self, ranges_config: Dict[str, Tuple[int, int]],
                                    total_nodes: int, area: int) -> Dict[str, int]:
        """範囲指定からランダムに各ノードタイプの個数を決定"""

        # Step 1: 下限値をすべて割り当て
        allocation = {}
        total_min = 0

        for node_type, (min_val, max_val) in ranges_config.items():
            allocation[node_type] = min_val
            total_min += min_val

        # Step 2: 下限値の合計が総ノード数を超えていないかチェック
        if total_min > total_nodes:
            print(f"警告: エリア{area}の下限値合計({total_min})が実際のノード数({total_nodes})を超えています。")
            # 下限値を比例縮小
            return self._scale_down_allocation(allocation, total_nodes)

        # Step 3: 残りノード数を各タイプにランダム配分
        remaining_nodes = total_nodes - total_min

        while remaining_nodes > 0:
            # 増やせるタイプのリストを作成
            expandable_types = []
            for node_type, (min_val, max_val) in ranges_config.items():
                current_count = allocation[node_type]
                if current_count < max_val:
                    expandable_types.append(node_type)

            if not expandable_types:
                # これ以上増やせない場合、battleで埋める
                allocation['battle'] = allocation.get('battle', 0) + remaining_nodes
                break

            # ランダムに1つ選んで1個追加
            chosen_type = random.choice(expandable_types)
            allocation[chosen_type] += 1
            remaining_nodes -= 1

        return allocation

    def _scale_down_allocation(self, allocation: Dict[str, int], target_total: int) -> Dict[str, int]:
        """下限値の合計が目標を超えた場合の比例縮小"""
        current_total = sum(allocation.values())

        if current_total <= target_total:
            return allocation

        # 比例縮小
        scaled_allocation = {}
        remaining_total = target_total

        # battleを優先的に残す
        for node_type in ['battle', 'w_battle', 'seiei', 'warm_event', 'event', 'bonus', 'shop', 'challenge', 'void']:
            if node_type in allocation and remaining_total > 0:
                original_count = allocation[node_type]
                # 比例計算（最低1個は保証、ただしshopとw_battleは必須）
                if node_type in ['shop', 'w_battle']:
                    scaled_count = min(original_count, remaining_total)
                else:
                    scaled_count = max(1, int(original_count * target_total / current_total))
                    scaled_count = min(scaled_count, remaining_total)

                scaled_allocation[node_type] = scaled_count
                remaining_total -= scaled_count

        return scaled_allocation

    def _adjust_config_down(self, config: Dict[str, int], target_total: int) -> Dict[str, int]:
        """設定個数を目標個数まで削減"""
        adjusted_config = config.copy()
        current_total = sum(adjusted_config.values())

        while current_total > target_total:
            # 最も多いタイプから1つずつ削る
            max_type = max(adjusted_config.keys(), key=lambda k: adjusted_config[k])
            if adjusted_config[max_type] > 0:
                adjusted_config[max_type] -= 1
                current_total -= 1
            else:
                break

        return adjusted_config

    def create_initial_node_types(self) -> Dict[str, str]:
        """初期ノードタイプ配置を作成"""
        all_node_types = {}

        # 各エリアのノードタイプを割り当て
        for area in [1, 2, 3]:
            area_types = self._assign_area_node_types(area)
            all_node_types.update(area_types)

        # エリア1と2で精鋭マスの上書き処理
        self._apply_seiei_override(all_node_types)

        return all_node_types

    def _apply_seiei_override(self, all_node_types: Dict[str, str]) -> None:
        """エリア1と2でランダムに2か所ずつを精鋭マスに上書き"""

        for area in [1, 2]:
            # 対象エリアの通常ノード（特殊マスを除く）を取得
            area_nodes = self._get_area_nodes(area)

            # 特殊マス（BOSS、チェックポイント、スタート）を除外
            overridable_nodes = []
            for node in area_nodes:
                if (node not in [self.start_node] + self.goal_nodes + self.checkpoint_nodes):
                    overridable_nodes.append(node)

            # ランダムに2か所選択
            if len(overridable_nodes) >= 2:
                selected_nodes = random.sample(overridable_nodes, 2)

                for node in selected_nodes:
                    all_node_types[node] = 'seiei'
            else:
                print(f"警告: エリア{area}で精鋭上書き可能なノードが2個未満です ({len(overridable_nodes)}個)")
