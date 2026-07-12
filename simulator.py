import random
import argparse
from typing import List, Tuple, Dict, Set, Optional
from collections import defaultdict
import copy

from config import GameConfig
from game_state import GameState
from map_graph import MapGraphMixin
from analyzer import AnalyzerMixin
from html_output import generate_html_report

# TODO: リファクタ完了時に削除する。リファクタ前後の出力一致確認用。
# 統計検証中は一時的に無効化
# random.seed(42)


class EnhancedSugorokuSimulation(MapGraphMixin, AnalyzerMixin):
    """ノードタイプを考慮したモンテカルロシミュレーションクラス（特殊操作対応）"""
    
    def __init__(self):
        # 変更：グラフ作成をランダム選択に変更
        self.graph, self.current_map_info = self._create_random_map_graph()
        
        # 変更後：定数から取得
        self.start_node = GameConfig.START_NODE
        self.goal_nodes = GameConfig.GOAL_NODES
        self.checkpoint_nodes = GameConfig.CHECKPOINT_NODES
        
        # 固定value設定（定数から取得）
        self.start_value = GameConfig.START_VALUE
        self.goal_value = GameConfig.GOAL_VALUE
        self.checkpoint_value = GameConfig.CHECKPOINT_VALUE

        # 特殊操作の改善閾値（定数から取得）
        self.improvement_threshold = GameConfig.IMPROVEMENT_THRESHOLD

        # エリア別ノードリストの事前計算（効率化）
        self.area_nodes = self._build_area_nodes_map()

        # マップパターン別キャッシュ（36通りあるが、同一パターンは使い回せる）
        self._reachability_cache_by_map = {}
        self._paths_cache_by_map = {}
        # 現在のマップ用キャッシュ参照（simulate_single_game で切り替わる）
        self._reachability_cache = {}
        self._paths_cache = {}

        # シミュレーション結果の保存領域（一切変更されない）
        self.saved_first_trial = None  # 初回試行の最終状態
        self.saved_best_trial = None   # 最高報酬試行の最終状態

        # クリア率分析用データ収集
        self.clearance_analysis_data = []  # (step, battle_count, cleared)のタプルのリスト
        # 詳細分析用データ収集（全試行・クリア試行分離）
        self.all_trials_analysis_data = []     # 全試行の(step, battle_count)
        self.clear_trials_analysis_data = []   # クリア試行の(step, battle_count)


        # 新規追加：足切り効果分析用の時間記録
        self.cutoff_time_analysis = {
            'no_cutoff_time': 0,  # 足切りなしの累計時間
            'cutoff_times': {}    # {cutoff_point_index: 累計時間}
        }

        # 足切り発生回数（HTMLレポート用）
        self.cutoff_counts_by_index: Dict[int, int] = {}
    def get_step_number_from_node(self, node: str) -> int:
        """ノードIDからマス数を取得"""
        return GameConfig.NODE_TO_STEP_MAPPING.get(node, 0)
    def get_node_value(self, node: str, game_state: GameState) -> int:
        """指定されたノードのvalueを取得（現在のノードタイプを考慮）"""
        if node == self.start_node:
            return self.start_value
        elif node in self.goal_nodes:
            return self.goal_value
        elif node in self.checkpoint_nodes:
            return self.checkpoint_value
        else:
            # 現在のノードタイプに基づいてvalueを決定
            node_type = game_state.get_node_type(node)
            if node_type in GameConfig.NODE_TYPE_CONFIGS:
                type_info = GameConfig.NODE_TYPE_CONFIGS[node_type]
                return random.choices(type_info['values'], weights=type_info['probabilities'])[0]
            else:
                # デフォルト（battle）
                return random.choices([1, 2, 3], weights=[0.8, 0.1, 0.1])[0]
    
    def get_node_expected_value(self, node: str, game_state: GameState, use_initial: bool = False) -> float:
        """ノードの期待値を取得"""
        if node == self.start_node:
            return float(self.start_value)
        elif node in self.goal_nodes:
            return float(self.goal_value)
        elif node in self.checkpoint_nodes:
            return float(self.checkpoint_value)
        else:
            # 初期タイプまたは現在のタイプに基づいて期待値を計算
            if use_initial:
                node_type = game_state.get_initial_node_type(node)
            else:
                node_type = game_state.get_node_type(node)
            
            if node_type in GameConfig.NODE_TYPE_CONFIGS:
                return GameConfig.NODE_TYPE_CONFIGS[node_type]['expected_value']
            else:
                return 1.3
    
    def calculate_max_expected_value_to_goal(self, start_node: str, target_goal: str, game_state: GameState) -> float:
        """指定ノードから目標ゴールまでの最大期待値を動的計画法で計算"""
        # ゲーム固有のキャッシュキーを使用
        cache_key = f"{start_node}->{target_goal}"
        if not hasattr(self, '_current_game_cache'):
            self._current_game_cache = {}
        
        memo = self._current_game_cache
        
        def dp(node: str) -> float:
            # 既に計算済みの場合
            if node in memo:
                return memo[node]
            
            # ゴールに到達した場合
            if node == target_goal:
                result = self.get_node_expected_value(node, game_state)
                memo[node] = result
                return result
            
            # 次のノードがない場合
            if node not in self.graph or not self.graph[node]:
                result = self.get_node_expected_value(node, game_state)
                memo[node] = result
                return result
            
            # 現在のノードの期待値
            current_value = self.get_node_expected_value(node, game_state)
            
            # 次のノードの中で最大の期待値を選択
            max_future_value = 0.0
            for next_node in self.graph[node]:
                # 目標ゴールに到達可能なノードのみ考慮
                if self._can_reach_goal_cached(next_node, target_goal):
                    future_value = dp(next_node)
                    max_future_value = max(max_future_value, future_value)
            
            result = current_value + max_future_value
            memo[node] = result
            return result
        
        return dp(start_node)
    
    def _can_reach_goal_cached(self, start_node: str, target_goal: str) -> bool:
        """指定ノードから目標ゴールに到達可能かをBFSで判定（キャッシュ効率化）"""
        cache_key = f"{start_node}->{target_goal}"
        if cache_key in self._reachability_cache:
            return self._reachability_cache[cache_key]
        
        result = self._can_reach_goal(start_node, target_goal)
        self._reachability_cache[cache_key] = result
        return result
    
    def _can_reach_goal(self, start_node: str, target_goal: str) -> bool:
        """指定ノードから目標ゴールに到達可能かをBFSで判定"""
        if start_node == target_goal:
            return True
        
        visited = set()
        queue = [start_node]
        
        while queue:
            current = queue.pop(0)
            if current in visited:
                continue
            visited.add(current)
            
            if current == target_goal:
                return True
            
            if current in self.graph:
                for next_node in self.graph[current]:
                    if next_node not in visited:
                        queue.append(next_node)
        
        return False
    
    def _determine_current_area_and_goal(self, current_node: str) -> Tuple[int, str]:
        """現在のノードからエリアと目標ゴールを決定"""
        if current_node == "S" or (current_node.startswith('A') and current_node != "AG"):
            return 1, "AG"  # エリア1
        elif current_node == "AG" or current_node == "BT" or (current_node.startswith('B') and current_node not in ["BG"]):
            return 2, "BG"  # エリア2
        elif current_node == "BG" or current_node == "CT" or (current_node.startswith('C') and current_node not in ["CG"]):
            return 3, "CG"  # エリア3
        else:
            return 3, "CG"  # デフォルト
    
    def find_all_paths_to_goal(self, start_node: str, target_goal: str) -> List[List[str]]:
        """指定ノードから目標ゴールまでの全経路を探索（グラフ不変なのでキャッシュ）"""
        cache_key = (start_node, target_goal)
        if cache_key in self._paths_cache:
            return self._paths_cache[cache_key]

        def dfs(current: str, path: List[str], visited: Set[str]) -> List[List[str]]:
            if current == target_goal:
                return [path + [current]]

            if current in visited or current not in self.graph:
                return []

            visited.add(current)
            all_paths = []

            for next_node in self.graph[current]:
                sub_paths = dfs(next_node, path + [current], visited.copy())
                all_paths.extend(sub_paths)

            return all_paths

        result = dfs(start_node, [], set())
        self._paths_cache[cache_key] = result
        return result
    
    def find_optimal_path_for_area(self, start_node: str, target_goal: str, game_state: GameState, debug_mode: bool = False) -> List[str]:
        """エリア内の最適経路を探索（初期ノードタイプで判定）"""
        all_paths = self.find_all_paths_to_goal(start_node, target_goal)
        
        if not all_paths:
            return []
        
        # 経路評価を一度だけ計算（効率化）
        path_evaluations = self._evaluate_paths(all_paths, game_state)
        
        # 最適経路を選択
        best_path_eval = self._select_best_path(path_evaluations)
        
        if debug_mode:
            self._print_path_analysis(start_node, target_goal, all_paths, best_path_eval, game_state)
        
        return best_path_eval['path']
    
    def _evaluate_paths(self, all_paths: List[List[str]], game_state: GameState) -> List[Dict]:
        """全経路を評価（初期タイプで評価）"""
        # 経路に出現するユニークノードを集約し、事前にタイプと期待値を計算する
        # （同じノードが全経路で何度も参照されるため、事前計算で劇的に速くなる）
        unique_nodes = set()
        for path in all_paths:
            unique_nodes.update(path)

        node_info = {}
        for node in unique_nodes:
            node_type = game_state.get_initial_node_type(node)
            expected_val = self._get_expected_value_for_node(node, node_type)
            node_info[node] = (node_type, expected_val)

        path_evaluations = []
        for path in all_paths:
            battle_count = 0
            total_expected = 0.0
            bonus_shop_count = 0

            for node in path:
                node_type, expected_val = node_info[node]

                if node_type == 'battle':
                    battle_count += 1
                elif node_type == 'bonus' or node_type == 'shop':
                    bonus_shop_count += 1

                total_expected += expected_val

            path_evaluations.append({
                'path': path,
                'battle_count': battle_count,
                'total_expected': total_expected,
                'path_length': len(path),
                'bonus_shop_count': bonus_shop_count
            })

        return path_evaluations
    
    def _get_expected_value_for_node(self, node: str, node_type: str) -> float:
        """ノードの期待値を取得（ヘルパーメソッド）"""
        if node == self.start_node:
            return GameConfig.START_VALUE
        elif node in self.goal_nodes:
            return GameConfig.GOAL_VALUE
        elif node in self.checkpoint_nodes:
            return GameConfig.CHECKPOINT_VALUE
        elif node_type in GameConfig.NODE_TYPE_CONFIGS:
            return GameConfig.NODE_TYPE_CONFIGS[node_type]['expected_value']
        else:
            return 1.3
    
    def _select_best_path(self, path_evaluations: List[Dict]) -> Dict:
        """最適経路を選択"""
        # 1. 最大battle数の経路を抽出
        max_battles = max(eval['battle_count'] for eval in path_evaluations)
        max_battle_paths = [eval for eval in path_evaluations if eval['battle_count'] == max_battles]
        
        # 2. 同数の場合は期待値で選択
        max_expected = max(path['total_expected'] for path in max_battle_paths)
        max_expected_paths = [eval for eval in max_battle_paths if abs(eval['total_expected'] - max_expected) < 0.001]
        
        # 3. 期待値も同じ場合は経路長で選択（長い方が良い）
        if len(max_expected_paths) > 1:
            max_length = max(path['path_length'] for path in max_expected_paths)
            max_length_paths = [eval for eval in max_expected_paths if eval['path_length'] == max_length]
            
            # 4. 経路長も同じ場合はbonus/shop数で選択（多い方が良い）
            if len(max_length_paths) > 1:
                max_bonus_shop = max(path['bonus_shop_count'] for path in max_length_paths)
                final_candidates = [eval for eval in max_length_paths if eval['bonus_shop_count'] == max_bonus_shop]
                
                # 5. それでも同じ場合はランダム選択
                best_path_eval = random.choice(final_candidates)
            else:
                best_path_eval = max_length_paths[0]
        else:
            best_path_eval = max_expected_paths[0]
        
        return best_path_eval
    
    def _print_path_analysis(self, start_node: str, target_goal: str, all_paths: List[List[str]], best_path_eval: Dict, game_state: GameState):
        """経路分析結果を出力"""
        print(f"\n=== エリア最適経路探索 ===")
        print(f"開始: {start_node} → 目標: {target_goal}")
        print(f"全経路数: {len(all_paths)}")
        print(f"最大battle数: {best_path_eval['battle_count']}")
        print(f"最適経路: {' -> '.join(best_path_eval['path'])}")
        print(f"  battle数: {best_path_eval['battle_count']}")
        print(f"  期待値: {best_path_eval['total_expected']:.2f}")
        print(f"  経路長: {best_path_eval['path_length']}")
        print(f"  bonus/shop数: {best_path_eval['bonus_shop_count']}")
    
    def apply_dice_success_on_planned_path(self, planned_path: List[str], current_position: str, game_state: GameState, debug_mode: bool = False) -> Optional[str]:
        """ダイス成功時の改善対象選択と適用（最適経路上のノードのみ、現在状態で判定）"""
        improvement_candidates = []
        
        # 現在地のインデックスを取得
        current_index = 0
        if current_position and current_position in planned_path:
            current_index = planned_path.index(current_position)
        
        for i, node in enumerate(planned_path):
            # 現在地より前のノードはスキップ
            if i <= current_index:
                continue
                
            # 特別ノード（S, G, T）は変換不可
            if (node == self.start_node or 
                node in self.goal_nodes or 
                node in self.checkpoint_nodes):
                continue
            
            # 現在のノードタイプで判定（重要：既に変換済みかチェック）
            current_node_type = game_state.get_node_type(node)
            initial_node_type = game_state.get_initial_node_type(node)
            
            # 現在のタイプがbattleの場合は既に変換済みなのでスキップ
            if current_node_type == 'battle':
                if debug_mode:
                    print(f"    {node}は既にbattleに変換済み（元:{initial_node_type} → 現在:{current_node_type}）")
                continue
            
            # 距離計算
            distance = i - current_index
            
            # 新規追加: 距離制限チェック
            if distance > GameConfig.MAX_CONVERSION_DISTANCE:
                if debug_mode:
                    print(f"    {node}は距離制限超過（距離{distance} > 制限{GameConfig.MAX_CONVERSION_DISTANCE}）")
                continue

            # 初期タイプの期待値で判定（改善効果計算用）
            initial_expected_val = GameConfig.NODE_TYPE_CONFIGS.get(initial_node_type, {}).get('expected_value', 1.3)
            
            # 閾値1.0未満のマスを改善対象とする（初期タイプで判定）
            if initial_expected_val < self.improvement_threshold:
                distance = i - current_index
                improvement_gain = 1.3 - initial_expected_val
                
                improvement_candidates.append({
                    'node': node,
                    'distance': distance,
                    'current_expected': initial_expected_val,
                    'improvement_gain': improvement_gain,
                    'node_type': initial_node_type,
                    'current_type': current_node_type,
                    'path_index': i
                })
        
        # 優先度1: 期待値1.0未満のマス
        if improvement_candidates:
            # 距離順にソート
            improvement_candidates.sort(key=lambda x: (x['distance'], -x['improvement_gain']))
            target = improvement_candidates[0]
            target_node = target['node']
            
            # 最終チェック：まだ変換されていないことを確認
            current_type = game_state.get_node_type(target_node)
            if current_type == 'battle':
                if debug_mode:
                    print(f"  警告: {target_node}は選択時点で既にbattle")
                return None
            
            # ノードタイプをbattleに変更
            game_state.convert_node(target_node, 'battle', current_position, "ダイス")
            
            if debug_mode:
                print(f"  ダイス成功: {target_node}({target['node_type']}) → battle (経路上の位置: {target['path_index']})")
                print(f"    距離: {target['distance']}, 改善効果: +{target['improvement_gain']:.1f}")
            
            return target_node
        
        # 優先度2: 期待値1.0未満がない場合、現在タイプがbattle以外のマスを変換
        if debug_mode:
            print("  期待値1.0未満なし、battle以外のマスを探索中...")
        
        non_battle_candidates = []
        for i, node in enumerate(planned_path):
            # 現在地より前のノードはスキップ
            if i <= current_index:
                continue
                
            # 特別ノード（S, G, T）は変換不可
            if (node == self.start_node or 
                node in self.goal_nodes or 
                node in self.checkpoint_nodes):
                continue
            
            # 現在状態で判定
            current_node_type = game_state.get_node_type(node)
            initial_node_type = game_state.get_initial_node_type(node)
            
            # 現在のタイプがbattle以外で、まだ変換されていないマスを対象とする
            if current_node_type != 'battle':
                distance = i - current_index
                non_battle_candidates.append({
                    'node': node,
                    'distance': distance,
                    'node_type': initial_node_type,
                    'current_type': current_node_type,
                    'path_index': i
                })
        
        if non_battle_candidates:
            # 距離の近い順にソート
            non_battle_candidates.sort(key=lambda x: x['distance'])
            target = non_battle_candidates[0]
            target_node = target['node']
            
            # ノードタイプをbattleに変更
            game_state.convert_node(target_node, 'battle', current_position, "ダイス")
            
            if debug_mode:
                print(f"  ダイス成功（battle以外変換）: {target_node}({target['current_type']}) → battle (経路上の位置: {target['path_index']})")
                print(f"    距離: {target['distance']}")
            
            return target_node
        
        if debug_mode:
            print("  ダイス成功: 改善対象なし（最適経路上に変換可能なマスがない）")
        
        return None
    
    def decide_special_ability_usage(self, next_node: str, dice_rerolls: int, cheat_remaining: int, 
                                current_node: str, planned_path: List[str], game_state: GameState,
                                debug_mode: bool = False) -> str:
        """特殊能力使用判断（現在状態を考慮した改善判断）"""
        next_node_type = game_state.get_node_type(next_node)
        
        # 現在のノードタイプで期待値を判定（既に変換済みの場合を考慮）
        if next_node_type == 'battle':
            # 既にbattleの場合は改善不要
            next_expected = 1.3
        else:
            # 初期ノードタイプで期待値を判定（改善効果計算用）
            initial_next_type = game_state.get_initial_node_type(next_node)
            next_expected = GameConfig.NODE_TYPE_CONFIGS.get(initial_next_type, {}).get('expected_value', 1.3)
        
        # 現在のエリアと残りエリア数を判定
        current_area, _ = self._determine_current_area_and_goal(current_node or next_node)
        
        # 残りエリアで変換可能な最大マス数を計算（定数から取得）
        remaining_convertible_areas = 0
        if current_area <= 1:
            remaining_convertible_areas += GameConfig.AREA2_MAX_CONVERTIBLE
            remaining_convertible_areas += GameConfig.AREA3_MAX_CONVERTIBLE
        elif current_area <= 2:
            remaining_convertible_areas += GameConfig.AREA3_MAX_CONVERTIBLE
        
        # 現在エリアの残りマス数（計画経路上のnext_nodeより先のマス、現在battleでないマスをカウント）
        current_area_remaining = 0
        if planned_path and next_node in planned_path:
            next_index = planned_path.index(next_node)
            for i in range(next_index, len(planned_path)):
                node = planned_path[i]
                # 特別ノード（S, G, T）は除外
                if (node != self.start_node and 
                    node not in self.goal_nodes and 
                    node not in self.checkpoint_nodes):
                    # 現在の状態でbattleでない場合のみカウント
                    current_type = game_state.get_node_type(node)
                    if current_type != 'battle':
                        current_area_remaining += 1
        
        total_remaining_convertible = current_area_remaining + remaining_convertible_areas
        
        # チートが十分に残っている場合（残りマス数より多い）の積極使用判断
        cheat_abundant = cheat_remaining > total_remaining_convertible
        
        # 新規追加: ダイス振り直しが十分に残っている場合の積極使用判断
        dice_abundant = dice_rerolls > total_remaining_convertible

        if debug_mode:
            print(f"    チート使用判断: エリア{current_area}, 残りチート{cheat_remaining}")
            print(f"    現在エリア残り非battleマス: {current_area_remaining}, 将来エリア最大マス: {remaining_convertible_areas}")
            print(f"    総残り変換可能マス: {total_remaining_convertible}, チート豊富: {cheat_abundant}")
            print(f"    次ノード{next_node}: 現在タイプ={next_node_type}, 期待値={next_expected:.1f}")
            print(f"    変換距離制限: {GameConfig.MAX_CONVERSION_DISTANCE}マス以内")
        
        # 既にbattleの場合は何もしない
        if next_node_type == 'battle':
            if debug_mode:
                print(f"    → {next_node}は既にbattleのため変換不要")
            return "no_action"
        
        # 1.0未満は即座に改善対象
        if next_expected < self.improvement_threshold:
            if debug_mode:
                print(f"    警告: {next_node}({next_node_type}, 期待値{next_expected:.1f})は{self.improvement_threshold}未満")
            
            # 特別ノードはチート対象外
            if (next_node == self.start_node or 
                next_node in self.goal_nodes or 
                next_node in self.checkpoint_nodes):
                if debug_mode:
                    print(f"    → {next_node}は特別ノードのため変換不可")
                return "no_action"
            
            # チート優先（確実性）
            if cheat_remaining > 0:
                if debug_mode:
                    print("    → チート使用で確実にbattleに変換")
                return "cheat_use"
            
            # チートがない場合はダイス振り直し
            elif dice_rerolls > 0:
                if debug_mode:
                    print("    → ダイス振り直しを試行")
                return "dice_reroll"
            else:
                if debug_mode:
                    print("    → 特殊能力なし、このまま通過（クリア確率激減）")
                return "no_action"
        
        # リソース（チート or 振り直し）が潤沢で、battleでないマスの場合は積極変換
        # 消費は常にチート優先（確実変換のため）。チート枯渇時のみ振り直し
        elif ((cheat_abundant or dice_abundant) and
            next_node_type != 'battle' and
            next_node_type != 'special' and
            next_node not in [self.start_node] + self.goal_nodes + self.checkpoint_nodes):
            if cheat_remaining > 0:
                if debug_mode:
                    print(f"    リソース潤沢につき積極変換: {next_node}({next_node_type}, 期待値{next_expected:.1f}) → チート使用")
                return "cheat_use"
            elif dice_rerolls > 0:
                if debug_mode:
                    print(f"    リソース潤沢につき積極変換: {next_node}({next_node_type}, 期待値{next_expected:.1f}) → 振り直し（チート枯渇）")
                return "dice_reroll"

        # 1.0以上なら通常通過
        else:
            if debug_mode:
                print(f"    {next_node}({next_node_type}, 期待値{next_expected:.1f})は許容範囲")
            return "no_action"
    
    def simulate_dice_reroll(self, next_node: str, planned_path: List[str], current_position: str, game_state: GameState, debug_mode: bool = False) -> bool:
        """ダイス振り直しのシミュレーション（最適経路上のノードのみ対象）"""
        dice_result = random.random() < (GameConfig.REROLL_DICE_SUCCESS_RATE  )  # 1/5の確率で成功
        
        if dice_result:
            if debug_mode:
                print("    ダイス振り直し成功!")
            # 変換処理は呼び出し元で行う（重複を避けるため）
            return True
        else:
            if debug_mode:
                print("    ダイス振り直し失敗...")
            return False
    
    def check_and_trigger_events(self, current_node: str, game_state: GameState, 
                                dice_rerolls_remaining: int, cheat_remaining: int, 
                                debug_mode: bool = False) -> Tuple[int, int]:
        """ノード到達時のイベントチェックと実行"""
        node_type = game_state.get_node_type(current_node)
        
        # ゲーム開始時のイベント（Sノードでのみ実行）
        if current_node == "S":
            dice_rerolls_remaining, cheat_remaining = self._check_start_events(
                game_state, dice_rerolls_remaining, cheat_remaining, debug_mode
            )
        
        # ボーナスマスでのイベント
        elif node_type == 'bonus':
            cheat_remaining = self._check_bonus_events(
                current_node, game_state, cheat_remaining, debug_mode
            )
        
        # ショップマスでのイベント
        elif node_type == 'shop':
            dice_rerolls_remaining, cheat_remaining = self._check_shop_events(
                current_node, game_state, dice_rerolls_remaining, cheat_remaining, debug_mode
            )
        
        # チェックポイントでのイベント
        elif current_node in self.checkpoint_nodes:
            dice_rerolls_remaining, cheat_remaining = self._check_checkpoint_events(
                current_node, game_state, dice_rerolls_remaining, cheat_remaining, debug_mode
            )
        
        return dice_rerolls_remaining, cheat_remaining
    
    def _check_start_events(self, game_state: GameState, dice_rerolls_remaining: int, 
                        cheat_remaining: int, debug_mode: bool) -> Tuple[int, int]:
        """ゲーム開始時のイベントチェック"""
        # チート回数増加アイテム（10%、1回限り、ゲーム中1個限り）
        if (not game_state.event_flags['start_cheat_gained'] and 
            game_state.can_acquire_item('cheat_item')):
            if random.random() < GameConfig.START_EVENT_RATE:
                cheat_remaining += GameConfig.CHEAT_ITEM_GAIN
                game_state.event_flags['start_cheat_gained'] = True
                game_state.acquire_item('cheat_item')
                game_state.add_action_log("S", "奇物：ひげの爆薬　チート＋１")
                if debug_mode:
                    print(f"  ゲーム開始時イベント: チート回数+1獲得")
        
        # ダイス振り直し回数増加アイテム（10%、1回限り、ゲーム中1個限り）
        if (not game_state.event_flags['start_dice_gained'] and 
            game_state.can_acquire_item('dice_item')):
            if random.random() < GameConfig.START_EVENT_RATE:
                dice_rerolls_remaining += GameConfig.DICE_ITEM_GAIN
                game_state.event_flags['start_dice_gained'] = True
                game_state.acquire_item('dice_item')
                game_state.add_action_log("S", "奇物：歯のやつ　ダイス＋４")
                if debug_mode:
                    print(f"  ゲーム開始時イベント: ダイス振り直し回数+4獲得")
        
        return dice_rerolls_remaining, cheat_remaining
    
    def _check_bonus_events(self, current_node: str, game_state: GameState, 
                           cheat_remaining: int, debug_mode: bool) -> int:
        """ボーナスマスでのイベントチェック"""
        # 大量チート獲得（1%、1回限り）
        if not game_state.event_flags['bonus_super_cheat_gained']:
            if random.random() < GameConfig.BONUS_SUPER_RATE:
                cheat_remaining += GameConfig.SUPER_CHEAT_GAIN
                game_state.event_flags['bonus_super_cheat_gained'] = True
                game_state.add_action_log(current_node, "ルアンイベント発生！チート＋１０")
                if debug_mode:
                    print(f"  ボーナスマス超レアイベント: チート回数+10獲得")
                return cheat_remaining
        
        # 通常チート獲得（15%、複数回可能）
        if random.random() < GameConfig.BONUS_NORMAL_RATE:
            cheat_remaining += GameConfig.CHEAT_ITEM_GAIN
            game_state.add_action_log(current_node, "ピクセルワールドイベント　チート＋１")
            if debug_mode:
                print(f"  ボーナスマスイベント: チート回数+1獲得")
        
        return cheat_remaining
    
    def _check_shop_events(self, current_node: str, game_state: GameState, 
                        dice_rerolls_remaining: int, cheat_remaining: int, 
                        debug_mode: bool) -> Tuple[int, int]:
        """ショップマスでのイベントチェック（1回限り、ゲーム中各アイテム1個限り）"""
        if current_node in game_state.visited_shops:
            return dice_rerolls_remaining, cheat_remaining
        
        game_state.visited_shops.add(current_node)
        
        # チート回数増加アイテム（10%、ゲーム中1個限り）
        if game_state.can_acquire_item('cheat_item'):
            if random.random() < GameConfig.SHOP_ITEM_RATE:
                cheat_remaining += GameConfig.CHEAT_ITEM_GAIN
                game_state.acquire_item('cheat_item')
                game_state.add_action_log(current_node, "奇物：ひげの爆薬　チート＋１")
                if debug_mode:
                    print(f"  ショップでアイテム購入: チート回数+1獲得")
        
        # ダイス振り直し回数増加アイテム（10%、ゲーム中1個限り）
        if game_state.can_acquire_item('dice_item'):
            if random.random() < GameConfig.SHOP_ITEM_RATE:
                dice_rerolls_remaining += GameConfig.DICE_ITEM_GAIN
                game_state.acquire_item('dice_item')
                game_state.add_action_log(current_node, "奇物：歯のやつ　ダイス＋４")
                if debug_mode:
                    print(f"  ショップでアイテム購入: ダイス振り直し回数+4獲得")
        
        return dice_rerolls_remaining, cheat_remaining
    
    def _check_checkpoint_events(self, current_node: str, game_state: GameState, 
                                dice_rerolls_remaining: int, cheat_remaining: int, 
                                debug_mode: bool) -> Tuple[int, int]:
        """チェックポイントでのイベントチェック（確定+1、アイテムは1回限り、ゲーム中各アイテム1個限り）"""
        # エリア2とエリア3のチェックポイントで確定ダイス+1
        if current_node in ["BT", "CT"]:
            dice_rerolls_remaining += 1
            game_state.add_action_log(current_node, "チェックポイント通過　ダイス＋１")
            if debug_mode:
                print(f"  チェックポイント確定報酬: ダイス振り直し回数+1獲得")
        
        # 1回限りのアイテムイベント
        if current_node in game_state.visited_checkpoints:
            return dice_rerolls_remaining, cheat_remaining
        
        game_state.visited_checkpoints.add(current_node)
        
        # チート回数増加アイテム（10%、ゲーム中1個限り）
        if game_state.can_acquire_item('cheat_item'):
            if random.random() < GameConfig.CHECKPOINT_ITEM_RATE:
                cheat_remaining += GameConfig.CHEAT_ITEM_GAIN
                game_state.acquire_item('cheat_item')
                game_state.add_action_log(current_node, "奇物：ひげの爆薬　チート＋１")
                if debug_mode:
                    print(f"  チェックポイント報酬: チート回数+1獲得")
        
        # ダイス振り直し回数増加アイテム（10%、ゲーム中1個限り）
        if game_state.can_acquire_item('dice_item'):
            if random.random() < GameConfig.CHECKPOINT_ITEM_RATE:
                dice_rerolls_remaining += GameConfig.DICE_ITEM_GAIN
                game_state.acquire_item('dice_item')
                game_state.add_action_log(current_node, "奇物：歯のやつ　ダイス＋４")
                if debug_mode:
                    print(f"  チェックポイント報酬: ダイス振り直し回数+4獲得")
        
        return dice_rerolls_remaining, cheat_remaining
    
    def simulate_single_game(self, debug_mode: bool = False) -> Tuple[int, List[str], Dict[str, str], Dict[str, float], List[Dict], Dict[str, Dict], GameState, int]:
        """1回のゲームをシミュレーション"""
        # 毎試行マップをランダム再生成（本来の仕様）
        self.graph, self.current_map_info = self._create_random_map_graph()
        self.area_nodes = self._build_area_nodes_map()

        # マップパターン別のキャッシュに切り替え（同一マップなら再利用）
        map_key = (self.current_map_info['area1_pattern'],
                   self.current_map_info['area2_pattern'])
        self._reachability_cache = self._reachability_cache_by_map.setdefault(map_key, {})
        self._paths_cache = self._paths_cache_by_map.setdefault(map_key, {})

        # 期待値キャッシュは initial_node_types 依存なので試行ごとにクリア
        self._current_game_cache = {}

        # 詳細判断情報を収集する辞書
        node_decisions = {}
        
        # ①初期状態のノードタイプを作成
        initial_node_types = self.create_initial_node_types()
        
        # ゲーム状態を初期化
        game_state = GameState(initial_node_types)
        
        if debug_mode:
            self._print_initial_setup(game_state)
        
        # 特殊操作の残り回数（定数から取得）
        dice_rerolls_remaining = GameConfig.INITIAL_DICE_REROLLS
        cheat_remaining = GameConfig.INITIAL_CHEAT_COUNT
        
        # ゲーム状態
        current_node = self.start_node
        total_value = 0
        path = []
        path_details = []
        
        # エリア別の最適経路計画
        planned_paths = {}
        
        while current_node is not None:
            # 現在のノードのvalueを取得
            node_value = self.get_node_value(current_node, game_state)
            total_value += node_value
            path.append(current_node)
            
            # 変更：マス数判定をノードIDベースに変更
            current_step = self.get_step_number_from_node(current_node)
            if current_step <= GameConfig.MAX_STEP_FOR_ANALYSIS and total_value <= GameConfig.MAX_BATTLE_FOR_ANALYSIS:
                # クリア率分析用データの記録処理は後で実行
                pass

            # ノード詳細情報を記録（リソース情報付き）
            node_detail = self._create_node_detail_with_resources(
                current_node, node_value, total_value, game_state, dice_rerolls_remaining, cheat_remaining
            )
            path_details.append(node_detail)
            
            # 詳細判断情報を初期化
            self._initialize_node_decision(current_node, node_decisions, node_detail, game_state)
            
            # ノード到達時のイベントチェック
            dice_rerolls_remaining, cheat_remaining = self.check_and_trigger_events(
                current_node, game_state, dice_rerolls_remaining, cheat_remaining, debug_mode
            )
            
            # 終端ノードの場合は終了
            if current_node == "CG":
                break
            
            # エリア開始時の最適経路計画
            self._plan_area_path_if_needed(current_node, planned_paths, game_state, debug_mode)
            
            # 次のノードを決定
            next_node = self._determine_next_node(current_node, planned_paths, game_state)
            
            if next_node is None:
                break
            
            # 次のノード情報を記録
            node_decisions[current_node]['next_node'] = next_node
            
            # 移動前の規定ダイスロール（AGとBGでは実行しない）
            dice_result = False
            if current_node not in ["AG", "BG"]:
                dice_result = random.random() < (GameConfig.REGULAR_DICE_SUCCESS_RATE)
            node_decisions[current_node]['dice_roll_success'] = dice_result

            # 新規追加: このマスでの変換実行フラグ
            conversion_performed_this_node = False

            # ②ダイス成功時の処理（変換時にログ記録）
            converted_node = None
            if dice_result:
                converted_node = self._handle_dice_success_with_flag(dice_result, current_node, planned_paths, node_decisions, game_state, debug_mode)
                if converted_node is not None:
                    conversion_performed_this_node = True

            # 規定ダイスの結果を必ずログ記録（ボスマス除く）
            if current_node not in ["AG", "BG"]:
                if dice_result:
                    if converted_node is not None:
                        detail = game_state.conversion_logs.get(converted_node, "→バトル")
                        game_state.add_action_log(current_node, f"規定ダイス → 成功（{converted_node}：{detail}）")
                    else:
                        game_state.add_action_log(current_node, "規定ダイス → 成功（変換対象なし）")
                else:
                    game_state.add_action_log(current_node, "規定ダイス → 失敗")

            # 次のノードでの特殊操作判断と実行（AGとBGでは実行しない）
            if current_node not in ["AG", "BG"] and not conversion_performed_this_node:
                dice_rerolls_remaining, cheat_remaining = self._handle_special_abilities(
                    next_node, dice_rerolls_remaining, cheat_remaining, 
                    current_node, planned_paths, node_decisions, game_state, debug_mode
                )
            elif conversion_performed_this_node and debug_mode:
                print(f"  {current_node}で既に変換実行済みのため、特殊操作をスキップ")
            
            # 次のノードに移動
            current_node = next_node
        


            # 汎用的な足切り判定を変更
            cutoff_applied = False
            cutoff_point_index = None
            for i, (step_threshold, battle_threshold) in enumerate(GameConfig.CUTOFF_RULES):
                if current_step == step_threshold:
                    if total_value < battle_threshold:
                        if debug_mode:
                            print(f"足切り発動: {step_threshold}マス目でバトル数{total_value}が閾値{battle_threshold}未満")
                        cutoff_applied = True
                        cutoff_point_index = i
                        break

            if cutoff_applied:
                # ゲーム時間を計算（現在の経路長 × ノードあたりの時間）
                game_time_seconds = GameConfig.TIME_PER_NODE_SECONDS + (len(path) * GameConfig.TIME_PER_NODE_SECONDS)
                # 足切り時用の空の辞書を作成
                empty_node_types = {}
                empty_expected_values = {}
                return -1, path, empty_node_types, empty_expected_values, path_details, node_decisions, game_state, game_time_seconds, cutoff_point_index

        # 各ノードから各エリアゴールまでの期待値を事前計算
        node_to_goal_expected_values = self._calculate_all_expected_values(game_state)
        
        # 最終状態の辞書を作成（従来の形式との互換性のため）
        final_node_types = game_state.current_node_types.copy()

        # ゲーム時間を計算（ゲーム開始30秒 + 経路長 × ノードあたりの時間）
        game_time_seconds = GameConfig.TIME_PER_NODE_SECONDS + (len(path) * GameConfig.TIME_PER_NODE_SECONDS)

        # 新規追加：クリア率分析用データの記録
        final_cleared = (total_value >= GameConfig.FIXED_THRESHOLD) and (total_value != -1)
    
        # 各ステップでの状況を記録
        cumulative_battles = 0
        # 新規追加：詳細分析用データの記録
        for i, detail in enumerate(path_details):
            node = detail['node']
            current_step = self.get_step_number_from_node(node)
            cumulative_battles = detail['cumulative_battles']
            
            # 分析範囲内の場合のみ記録
            if current_step <= GameConfig.MAX_STEP_FOR_ANALYSIS and cumulative_battles <= GameConfig.MAX_BATTLE_FOR_ANALYSIS:
                # 既存のクリア率分析用データも記録（従来のフォーマット維持）
                self.clearance_analysis_data.append((current_step, cumulative_battles, final_cleared))
                
                # 全試行データに記録
                self.all_trials_analysis_data.append((current_step, cumulative_battles))
                
                # クリア試行データに記録（足切りでない場合のみ）
                if final_cleared and total_value != -1:
                    self.clear_trials_analysis_data.append((current_step, cumulative_battles))


        return total_value, path, final_node_types, node_to_goal_expected_values, path_details, node_decisions, game_state, game_time_seconds, None       

    def _print_initial_setup(self, game_state: GameState):
        """初期設定情報を出力"""
        print("\n" + "="*60)
        print("初期ノードタイプ配置")
        print("="*60)
        
        for area in [1, 2, 3]:
            area_nodes = self._get_area_nodes(area)
            print(f"\nエリア{area} ({len(area_nodes)}ノード):")
            
            # エリア設定情報
            if area in GameConfig.AREA_NODE_TYPE_RANGES:
                ranges = GameConfig.AREA_NODE_TYPE_RANGES[area]
                print(f"  範囲設定: {ranges}")
                min_total = sum(min_val for min_val, max_val in ranges.values())
                max_total = sum(max_val for min_val, max_val in ranges.values())
                print(f"  合計範囲: {min_total}-{max_total}")
            
            # 新規追加: 精鋭上書き情報
            if area in [1, 2]:
                print(f"  精鋭上書き: ランダム2か所を精鋭に変更")

            # 実際の配置
            type_count = {}
            seiei_override_nodes = []  # 精鋭上書きされたノードを記録

            for node in sorted(area_nodes):
                node_type = game_state.get_initial_node_type(node)
                expected_val = GameConfig.NODE_TYPE_CONFIGS.get(node_type, {}).get('expected_value', '不明')
                # 精鋭上書きの判定（この時点では判定できないので、実際の配置結果から推測）
                override_marker = ""
                if node_type == 'seiei' and area in [1, 2]:
                    # 実際には元のタイプは分からないが、精鋭として表示
                    override_marker = " ★上書き候補★"
                    seiei_override_nodes.append(node)

                print(f"    {node}: {node_type} (期待値: {expected_val})")
                type_count[node_type] = type_count.get(node_type, 0) + 1
            
            print(f"  実際の配置数: {type_count}")
            print(f"  実際の総数: {sum(type_count.values())}")
            # 精鋭上書き結果の表示
            if area in [1, 2] and seiei_override_nodes:
                print(f"  精鋭マス位置: {', '.join(seiei_override_nodes)}")

    def _create_node_detail(self, current_node: str, node_value: int, total_value: int, game_state: GameState) -> Dict:
        """ノード詳細情報を作成"""
        current_type = game_state.get_node_type(current_node)
        initial_type = game_state.get_initial_node_type(current_node)
        
        node_detail = {
            'node': current_node,
            'node_type': current_type,
            'value_gained': node_value,
            'cumulative_battles': total_value,
            'was_converted': False,
            'original_type': initial_type
        }

        # 変換判定を正確に実行（経路詳細用）
        if (current_node not in [self.start_node] + self.goal_nodes + self.checkpoint_nodes):
            # 変換判定：初期タイプと現在のタイプが異なり、現在がbattleの場合
            if initial_type != current_type and current_type == 'battle':
                node_detail['was_converted'] = True

        return node_detail

    def _create_node_detail_with_resources(self, current_node: str, node_value: int, total_value: int, 
                                         game_state: GameState, dice_remaining: int, cheat_remaining: int) -> Dict:
        """リソース情報付きのノード詳細情報を作成"""
        node_detail = self._create_node_detail(current_node, node_value, total_value, game_state)
        node_detail['dice_remaining'] = dice_remaining
        node_detail['cheat_remaining'] = cheat_remaining
        return node_detail

    def _initialize_node_decision(self, current_node: str, node_decisions: Dict, node_detail: Dict, game_state: GameState):
        """ノード判断情報を初期化"""
        if current_node not in node_decisions:
            current_type = game_state.get_node_type(current_node)
            initial_type = game_state.get_initial_node_type(current_node)
            
            node_decisions[current_node] = {
                'node_type': current_type,
                'original_type': initial_type,
                'current_type': current_type,
                'value_gained': node_detail['value_gained'],
                'cumulative_battles': node_detail['cumulative_battles'],
                'was_converted': node_detail.get('was_converted', False),
                'dice_roll_success': False,
                'dice_conversion_target': None,
                'dice_conversion_from': None,
                'dice_conversion_to': None,
                'special_action': None,
                'special_target': None,
                'special_from': None,
                'special_to': None,
                'next_node': None
            }

    def _plan_area_path_if_needed(self, current_node: str, planned_paths: Dict, game_state: GameState, debug_mode: bool):
        """必要に応じてエリアの最適経路を計画"""
        current_area, target_goal = self._determine_current_area_and_goal(current_node)
        
        # エリアの最初のノード（S, AG, BG）での経路計画
        if (current_node == "S" or 
            current_node == "AG" or 
            current_node == "BG"):
            
            if debug_mode:
                print(f"\n" + "="*50)
                print(f"エリア{current_area}最適経路計画 ({current_node} → {target_goal})")
                print("="*50)
            
            planned_path = self.find_optimal_path_for_area(current_node, target_goal, game_state, debug_mode)
            planned_paths[current_area] = planned_path
            
            if debug_mode and planned_path:
                self._print_path_details(planned_path, game_state)

    def _print_path_details(self, planned_path: List[str], game_state: GameState):
        """計画経路の詳細を出力"""
        print(f"\n決定された最適経路:")
        print(f"  経路: {' → '.join(planned_path)}")
        print(f"  経路長: {len(planned_path)}")
        
        # 経路上の各ノードの詳細分析
        battle_count = 0
        total_expected = 0.0
        conversion_candidates = []
        
        print(f"\n経路上のノード詳細:")
        for i, node in enumerate(planned_path):
            if node == self.start_node:
                node_type = 'special'
                expected_val = GameConfig.START_VALUE
            elif node in self.goal_nodes:
                node_type = 'special'
                expected_val = GameConfig.GOAL_VALUE
            elif node in self.checkpoint_nodes:
                node_type = 'special'
                expected_val = GameConfig.CHECKPOINT_VALUE
            else:
                node_type = game_state.get_initial_node_type(node)
                expected_val = GameConfig.NODE_TYPE_CONFIGS.get(node_type, {}).get('expected_value', 1.3)
            
            if node_type == 'battle':
                battle_count += 1
            elif (node_type != 'special' and 
                expected_val < GameConfig.IMPROVEMENT_THRESHOLD):
                conversion_candidates.append((node, node_type, expected_val))
            
            total_expected += expected_val
            
            print(f"    {i+1:2d}. {node}: {node_type} (期待値: {expected_val:.2f})")
        
        print(f"\n経路統計:")
        print(f"  Battle数: {battle_count}")
        print(f"  総期待値: {total_expected:.2f}")
        print(f"  改善候補数: {len(conversion_candidates)}")
        
        if conversion_candidates:
            print(f"  改善候補:")
            for node, ntype, exp_val in conversion_candidates:
                print(f"    {node}: {ntype} (期待値: {exp_val:.2f} → 1.3で +{1.3-exp_val:.2f})")

    def _determine_next_node(self, current_node: str, planned_paths: Dict, game_state: GameState) -> str:
        """次のノードを決定"""
        current_area, _ = self._determine_current_area_and_goal(current_node)
        
        if current_area in planned_paths and len(planned_paths[current_area]) > 1:
            try:
                current_index = planned_paths[current_area].index(current_node)
                if current_index + 1 < len(planned_paths[current_area]):
                    return planned_paths[current_area][current_index + 1]
                else:
                    return None
            except ValueError:
                return self.choose_best_next_node(current_node, game_state, False)
        else:
            return self.choose_best_next_node(current_node, game_state, False)

    def _handle_dice_success_with_flag(self, dice_result: bool, current_node: str, planned_paths: Dict, 
                                    node_decisions: Dict, game_state: GameState, debug_mode: bool) -> Optional[str]:
        """ダイス成功時の処理（変換実行有無を返す）"""
        if not dice_result:
            return None
            
        current_area, _ = self._determine_current_area_and_goal(current_node)
        if current_area not in planned_paths:
            return None
            
        if debug_mode:
            print(f"\n規定ダイス成功！ ({current_node}で)")
            print(f"改善候補を探索中...")
        
        converted_node = self.apply_dice_success_on_planned_path(planned_paths[current_area], current_node, game_state, debug_mode)
        if converted_node:
            # GameStateで変換ログが自動記録される
            initial_type = game_state.get_initial_node_type(converted_node)
            
            node_decisions[current_node]['dice_conversion_target'] = converted_node
            node_decisions[current_node]['dice_conversion_from'] = initial_type
            node_decisions[current_node]['dice_conversion_to'] = 'battle'
            
            if debug_mode:
                print(f"変換成功: {converted_node} ({initial_type} → battle)")
            
            return converted_node
        
        return None

    def _handle_special_abilities(self, next_node: str, dice_rerolls_remaining: int, cheat_remaining: int,
                                current_node: str, planned_paths: Dict, node_decisions: Dict, 
                                game_state: GameState, debug_mode: bool) -> Tuple[int, int]:
        """特殊能力の処理"""
        current_area, _ = self._determine_current_area_and_goal(current_node)
        
        # 次のノードでの特殊操作判断
        special_action = self.decide_special_ability_usage(
            next_node, dice_rerolls_remaining, cheat_remaining, 
            current_node, planned_paths.get(current_area, []), game_state, debug_mode
        )
        
        # 特殊操作の実行
        if special_action == "cheat_use":
            self._execute_cheat(next_node, current_node, node_decisions, game_state, debug_mode)
            cheat_remaining -= 1
        
        elif special_action == "dice_reroll":
            dice_rerolls_remaining, cheat_remaining, conversion_performed = self._execute_dice_reroll_with_limit(
                next_node, current_node, planned_paths, node_decisions, 
                game_state, dice_rerolls_remaining, cheat_remaining, debug_mode
            )
            # ダイス振り直しで変換が成功した場合は終了
            if conversion_performed:
                return dice_rerolls_remaining, cheat_remaining
        
        return dice_rerolls_remaining, cheat_remaining

    def _execute_cheat(self, next_node: str, current_node: str, node_decisions: Dict, 
                      game_state: GameState, debug_mode: bool):
        """チート実行"""
        # チート前の初期タイプを記録
        initial_next_type = game_state.get_initial_node_type(next_node)
        
        # GameStateで変換とログ記録
        game_state.convert_node(next_node, 'battle', current_node, "チート")
        game_state.add_action_log(current_node, f"チート → {next_node}（{initial_next_type}→バトル）")

        node_decisions[current_node]['special_action'] = 'cheat'
        node_decisions[current_node]['special_target'] = next_node
        node_decisions[current_node]['special_from'] = initial_next_type
        node_decisions[current_node]['special_to'] = 'battle'
        
        if debug_mode:
            print(f"チート使用: {next_node} ({initial_next_type} → battle)")

    def _execute_dice_reroll_with_limit(self, next_node: str, current_node: str, planned_paths: Dict,
                                    node_decisions: Dict, game_state: GameState, dice_rerolls_remaining: int, 
                                    cheat_remaining: int, debug_mode: bool) -> Tuple[int, int, bool]:
        """ダイス振り直し実行（変換成功時は即座に終了）"""
        current_area, _ = self._determine_current_area_and_goal(current_node)
        
        dice_reroll_logs = []
        reroll_attempt = 1
        max_attempts = dice_rerolls_remaining
        conversion_performed = False
        
        while dice_rerolls_remaining > 0:
            if debug_mode:
                print(f"ダイス振り直し{reroll_attempt}回目実行...")
            
            reroll_success = self.simulate_dice_reroll(
                next_node, planned_paths.get(current_area, []), current_node, game_state, debug_mode
            )
            
            dice_rerolls_remaining -= 1
            
            if reroll_success:
                # 成功時の処理
                if current_area in planned_paths:
                    converted_node = self.apply_dice_success_on_planned_path(planned_paths[current_area], current_node, game_state, debug_mode)
                    if converted_node:
                        reroll_from = game_state.get_initial_node_type(converted_node)
                        dice_reroll_logs.append(f"ダイス振り直し{reroll_attempt}回目→成功（{converted_node}：{reroll_from}→バトル）")
                        
                        # 成功したら変換実行フラグを立てて終了
                        node_decisions[current_node]['special_action'] = 'dice_reroll'
                        node_decisions[current_node]['special_target'] = converted_node
                        node_decisions[current_node]['special_from'] = reroll_from
                        node_decisions[current_node]['special_to'] = 'battle'
                        conversion_performed = True
                        break
                    else:
                        dice_reroll_logs.append(f"ダイス振り直し{reroll_attempt}回目→失敗（対象なし）")
                else:
                    dice_reroll_logs.append(f"ダイス振り直し{reroll_attempt}回目→失敗（経路なし）")
            else:
                dice_reroll_logs.append(f"ダイス振り直し{reroll_attempt}回目→失敗")
            
            reroll_attempt += 1
            
            # 無限ループ防止
            if reroll_attempt > max_attempts:
                break
        
        # ログを記録
        for log in dice_reroll_logs:
            game_state.add_action_log(current_node, log)
        
        # 最終的に失敗した場合の処理
        if not conversion_performed:
            node_decisions[current_node]['special_action'] = 'dice_reroll'
            node_decisions[current_node]['special_target'] = None
            node_decisions[current_node]['special_from'] = None
            node_decisions[current_node]['special_to'] = None
            
            # 振り直し後の再判断（次ノードの期待値チェック）
            if self.get_node_expected_value(next_node, game_state, use_initial=True) < GameConfig.IMPROVEMENT_THRESHOLD:
                if cheat_remaining > 0:
                    initial_next_type_for_cheat = game_state.get_initial_node_type(next_node)
                    game_state.convert_node(next_node, 'battle', current_node, "追加チート")
                    game_state.add_action_log(current_node, f"追加チート → {next_node}（{initial_next_type_for_cheat}→バトル）")

                    if 'additional_cheat' not in node_decisions[current_node]:
                        node_decisions[current_node]['additional_cheat'] = {
                            'target': next_node,
                            'from': initial_next_type_for_cheat,
                            'to': 'battle'
                        }
                    
                    cheat_remaining -= 1
                    conversion_performed = True  # 追加チートでも変換実行扱い
                            
                    if debug_mode:
                        print(f"振り直し失敗後の追加チート: {next_node} ({initial_next_type_for_cheat} → battle)")
        
        return dice_rerolls_remaining, cheat_remaining, conversion_performed

    def choose_best_next_node(self, current_node: str, game_state: GameState, debug_mode: bool = False) -> str:
        """現在のノードから最適な次のノードを選択（従来のロジック）"""
        if current_node not in self.graph or not self.graph[current_node]:
            return None
        
        next_nodes = self.graph[current_node]
        if len(next_nodes) == 1:
            return next_nodes[0]
        
        # 現在のエリアの目標ゴールを決定
        current_area, target_goal = self._determine_current_area_and_goal(current_node)
        
        best_node = None
        best_expected_value = -float('inf')
        
        if debug_mode:
            print(f"\nノード{current_node}({game_state.get_node_type(current_node)})から選択: エリア{current_area}, 目標={target_goal}")
            print(f"選択肢: {next_nodes}")
        
        # 各候補ノードの期待値を計算
        node_evaluations = []
        for next_node in next_nodes:
            # そのノードから目標ゴールまでの期待値を計算
            if self._can_reach_goal_cached(next_node, target_goal):
                expected_value = self.calculate_max_expected_value_to_goal(next_node, target_goal, game_state)
                node_evaluations.append((next_node, expected_value))
                
                if debug_mode:
                    node_type = game_state.get_node_type(next_node)
                    immediate_value = self.get_node_expected_value(next_node, game_state)
                    print(f"  {next_node}({node_type}): 即座期待値={immediate_value:.3f}, 総期待値={expected_value:.3f}")
                
                if expected_value > best_expected_value:
                    best_expected_value = expected_value
                    best_node = next_node
            else:
                if debug_mode:
                    print(f"  {next_node}: 到達不可")
        
        # 同じ期待値の場合は、ランダムに選択（より自然な分布のため）
        if node_evaluations:
            # 最高期待値を持つノードを全て取得
            max_total_value = max(eval[1] for eval in node_evaluations)
            best_nodes = [node for node, value in node_evaluations if abs(value - max_total_value) < 0.001]
            
            if len(best_nodes) > 1:
                best_node = random.choice(best_nodes)
                if debug_mode:
                    print(f"  複数の最適解からランダムに選択: {best_node}")
        
        if debug_mode and best_node:
            print(f"  → 最終選択: {best_node} (期待値={best_expected_value:.3f})")
        
        return best_node


    def _calculate_all_expected_values(self, game_state: GameState) -> Dict[str, float]:
        """各ノードから各エリアゴールまでの期待値を事前計算"""
        node_to_goal_expected_values = {}
        
        for node in self.graph.keys():
            if node == "S" or (node.startswith('A') and node != "AG"):
                if self._can_reach_goal_cached(node, "AG"):
                    node_to_goal_expected_values[node] = self.calculate_max_expected_value_to_goal(node, "AG", game_state)
            elif node == "AG" or node == "BT" or (node.startswith('B') and node not in ["BG"]):
                if self._can_reach_goal_cached(node, "BG"):
                    node_to_goal_expected_values[node] = self.calculate_max_expected_value_to_goal(node, "BG", game_state)
            elif node == "BG" or node == "CT" or (node.startswith('C') and node not in ["CG"]):
                if self._can_reach_goal_cached(node, "CG"):
                    node_to_goal_expected_values[node] = self.calculate_max_expected_value_to_goal(node, "CG", game_state)
            elif node == "CG":
                node_to_goal_expected_values[node] = self.get_node_expected_value(node, game_state)
        
        return node_to_goal_expected_values

    def _update_best_trial_if_improved(self, total_value: int, best_result: int,
                                        trial_number: int, final_snapshot: Dict,
                                        path: List[str], path_details: List[Dict],
                                        node_decisions: Dict) -> int:
        """最高報酬を更新した場合のみ best_trial を上書き保存。新しい best_result を返す。"""
        if total_value > best_result:
            self.saved_best_trial = final_snapshot
            self.saved_best_trial['trial_number'] = trial_number
            self.saved_best_trial['total_value'] = total_value
            self.saved_best_trial['path'] = path.copy()
            self.saved_best_trial['path_details'] = copy.deepcopy(path_details)
            self.saved_best_trial['node_decisions'] = copy.deepcopy(node_decisions)
            return total_value
        return best_result

    def run_simulation_by_trials(self, num_trials: int, progress_callback=None, stop_event=None):
        """
        モンテカルロシミュレーションを実行

        progress_callback(current: int, total: int) が渡されれば進捗タイミングで呼ばれる。
        stop_event (threading.Event) が set されたらループを中断してそれまでの結果を返す。
        """
        results = []
        paths = []
        node_types_records = []
        expected_values_records = []
        path_details_records = []
        success_count = 0
        first_node_decisions = {}

        # 最高報酬の記録用
        best_result = -1
        
        success_times = []  # 成功するまでの累積時間のリスト
        current_session_time = 0  # 現在のセッション累積時間

        print(f"シミュレーション開始: {num_trials}回試行")
        print(f"マップパターン: {self.current_map_info}")
        print(f"閾値: {GameConfig.FIXED_THRESHOLD}")
        cutoff_desc = ", ".join([f"{step}マス目<{battles}バトル" for step, battles in GameConfig.CUTOFF_RULES])
        print(f"足切りライン: {cutoff_desc}")
        print("-" * 50)
        
        # 新規追加：分析用データをクリア
        self.clearance_analysis_data = []
        # 新規追加：詳細分析用データをクリア
        self.all_trials_analysis_data = []
        self.clear_trials_analysis_data = []


        for trial in range(num_trials):
            if stop_event is not None and stop_event.is_set():
                print(f"中断要求により停止（{trial:,} 試行で打ち切り）")
                break
            # 最初の試行のみデバッグモードで実行
            debug_mode = (trial == 0)
            if debug_mode:
                print(f"=== 試行 {trial + 1} (詳細情報収集) ===")
            
            total_value, path, node_types_used, node_to_goal_expected_values, path_details, node_decisions, game_state, game_time, cutoff_point_index = self.simulate_single_game(debug_mode)
            
            # 足切り判定（total_value が -1 の場合は足切り）
            if total_value == -1:
                if debug_mode:
                    print(f"試行{trial + 1}: 足切りにより終了")
                # 足切り時間を分類して記録
                if cutoff_point_index is not None:
                    if cutoff_point_index not in self.cutoff_time_analysis['cutoff_times']:
                        self.cutoff_time_analysis['cutoff_times'][cutoff_point_index] = 0
                    self.cutoff_time_analysis['cutoff_times'][cutoff_point_index] += game_time
                    self.cutoff_counts_by_index[cutoff_point_index] = self.cutoff_counts_by_index.get(cutoff_point_index, 0) + 1
                current_session_time += game_time
                continue  # 次の試行へ

            # 足切りされなかった場合の時間記録（成功・失敗問わず）
            self.cutoff_time_analysis['no_cutoff_time'] += game_time

            # ③試行終了時に最終状態を退避保存
            final_snapshot = game_state.create_final_snapshot()
            final_snapshot['graph'] = copy.deepcopy(self.graph)
            final_snapshot['map_info'] = dict(self.current_map_info)
            final_snapshot['path'] = path.copy()
            final_snapshot['path_details'] = copy.deepcopy(path_details)
            final_snapshot['total_value'] = total_value
            
            # 初回（最初にゴール到達できた試行）を保存
            if self.saved_first_trial is None:
                self.saved_first_trial = final_snapshot
                self.saved_first_trial['trial_number'] = trial + 1
                first_node_decisions = node_decisions
            
            # 最高報酬の場合は上書き保存
            best_result = self._update_best_trial_if_improved(
                total_value, best_result, trial + 1,
                final_snapshot, path, path_details, node_decisions
            )
            
            results.append(total_value)
            paths.append(path)
            node_types_records.append(node_types_used)
            expected_values_records.append(node_to_goal_expected_values)
            path_details_records.append(path_details)
            
            # 時間を累積
            current_session_time += game_time   

            if total_value >= GameConfig.FIXED_THRESHOLD:
                success_count += 1
                # 成功時の累積時間を記録
                success_times.append(current_session_time)
                # 次のセッション開始のため時間をリセット
                current_session_time = 0
            if debug_mode:
                print(f"試行1結果: 合計値={total_value}, 経路長={len(path)}")
            
            # 進捗表示（1000回ごと、ただし最初の10回は毎回）
            if trial < 10 or (trial + 1) % 1000 == 0:
                current_probability = success_count / len(results) if results else 0  # 足切りを除いた成功確率
                print(f"試行回数: {trial + 1:,} / 有効試行: {len(results):,} / 成功確率: {current_probability:.4f} / 現在の最高報酬: {best_result}")

            if progress_callback is not None:
                progress_callback(trial + 1, num_trials)
        
        probability = success_count / len(results) if results else 0  # 足切りを除いた成功確率

        self._last_mode_label = f"回数指定 {num_trials:,} 回"

        return probability, results, paths, node_types_records, expected_values_records, path_details_records, first_node_decisions, success_times

    def emit_html_report(self, results, success_times=None, mode_label: Optional[str] = None):
        """HTMLレポートを出力（カレントディレクトリに保存）。
        分析CSVは先にanalyze_results等で生成しておくこと。"""
        import os
        label = mode_label or getattr(self, "_last_mode_label", "（モード不明）")
        try:
            out_path = generate_html_report(
                output_dir=os.getcwd(),
                results=results,
                cutoff_counts=self.cutoff_counts_by_index,
                cutoff_rules_snapshot=list(GameConfig.CUTOFF_RULES),
                first_snapshot=self.saved_first_trial,
                best_snapshot=self.saved_best_trial,
                mode_label=label,
                success_times=success_times or [],
                time_per_node_seconds=GameConfig.TIME_PER_NODE_SECONDS,
            )
            print(f"HTMLレポートを保存しました: {out_path}")
        except Exception as e:
            print(f"HTMLレポート生成エラー: {e}")

    def run_simulation_by_successes(self, target_successes: int, progress_callback=None, stop_event=None):
        """
        指定回数成功するまでモンテカルロシミュレーションを実行

        progress_callback(current_success: int, target_successes: int) が渡されれば成功のたびに呼ばれる。
        stop_event (threading.Event) が set されたらループを中断してそれまでの結果を返す。
        """
        results = []
        paths = []
        node_types_records = []
        expected_values_records = []
        path_details_records = []
        success_count = 0
        first_node_decisions = {}

        # 最高報酬の記録用
        best_result = -1
        
        success_times = []  # 成功するまでの累積時間のリスト
        current_session_time = 0  # 現在のセッション累積時間
        
        total_trials = 0  # 総試行回数

        print(f"シミュレーション開始: {target_successes}回成功まで実行")
        print(f"閾値: {GameConfig.FIXED_THRESHOLD}")
        cutoff_desc = ", ".join([f"{step}マス目<{battles}バトル" for step, battles in GameConfig.CUTOFF_RULES])
        print(f"足切りライン: {cutoff_desc}")
        print("-" * 50)
        
        # 新規追加：分析用データをクリア
        self.clearance_analysis_data = []
        # 新規追加：詳細分析用データをクリア
        self.all_trials_analysis_data = []
        self.clear_trials_analysis_data = []
        
        while success_count < target_successes:
            if stop_event is not None and stop_event.is_set():
                print(f"中断要求により停止（{total_trials:,} 試行 / {success_count:,} 成功で打ち切り）")
                break
            total_trials += 1

            # 最初の試行と100回ごとにデバッグモードで実行
            debug_mode = (total_trials == 1)
            if debug_mode:
                print(f"=== 試行 {total_trials} (詳細情報収集) ===")
            
            total_value, path, node_types_used, node_to_goal_expected_values, path_details, node_decisions, game_state, game_time, cutoff_point_index = self.simulate_single_game(debug_mode)

            # 足切り判定（total_value が -1 の場合は足切り）
            if total_value == -1:
                if debug_mode:
                    print(f"試行{total_trials + 1}: 足切りにより終了")
                # 足切り時間を分類して記録
                if cutoff_point_index is not None:
                    if cutoff_point_index not in self.cutoff_time_analysis['cutoff_times']:
                        self.cutoff_time_analysis['cutoff_times'][cutoff_point_index] = 0
                    self.cutoff_time_analysis['cutoff_times'][cutoff_point_index] += game_time
                    self.cutoff_counts_by_index[cutoff_point_index] = self.cutoff_counts_by_index.get(cutoff_point_index, 0) + 1
                current_session_time += game_time
                continue  # 次の試行へ

            # 足切りされなかった場合の時間記録（成功・失敗問わず）
            self.cutoff_time_analysis['no_cutoff_time'] += game_time

            # ③試行終了時に最終状態を退避保存
            final_snapshot = game_state.create_final_snapshot()
            final_snapshot['graph'] = copy.deepcopy(self.graph)
            final_snapshot['map_info'] = dict(self.current_map_info)
            final_snapshot['path'] = path.copy()
            final_snapshot['path_details'] = copy.deepcopy(path_details)
            final_snapshot['total_value'] = total_value
            
            # 初回有効試行の場合は無条件で保存
            if len(results) == 0:
                self.saved_first_trial = final_snapshot
                self.saved_first_trial['trial_number'] = total_trials
                first_node_decisions = node_decisions
            
            # 最高報酬の場合は上書き保存
            best_result = self._update_best_trial_if_improved(
                total_value, best_result, total_trials,
                final_snapshot, path, path_details, node_decisions
            )
            
            results.append(total_value)
            paths.append(path)
            node_types_records.append(node_types_used)
            expected_values_records.append(node_to_goal_expected_values)
            path_details_records.append(path_details)
            
            # 時間を累積
            current_session_time += game_time   

            if total_value >= GameConfig.FIXED_THRESHOLD:
                success_count += 1
                # 成功時の累積時間を記録
                success_times.append(current_session_time)
                # 次のセッション開始のため時間をリセット
                current_session_time = 0
                
                print(f"成功 {success_count}/{target_successes}: 試行{total_trials}でクリア (バトル数: {total_value})")

                if progress_callback is not None:
                    progress_callback(success_count, target_successes)
            
            if debug_mode:
                print(f"試行1結果: 合計値={total_value}, 経路長={len(path)}")
            
            # 進捗表示（1000回ごと）
            if total_trials % 1000 == 0:
                current_probability = success_count / len(results) if results else 0
                print(f"総試行回数: {total_trials:,} / 有効試行: {len(results):,} / 成功回数: {success_count}/{target_successes} / 成功確率: {current_probability:.4f}")
        
        probability = success_count / len(results) if results else 0
        
        print(f"\n目標達成！ {target_successes}回の成功に {total_trials}回の試行が必要でした")

        self._last_mode_label = f"成功回数指定 {target_successes:,} 回"

        return probability, results, paths, node_types_records, expected_values_records, path_details_records, first_node_decisions, success_times
def main():
    """メイン実行関数"""
    parser = argparse.ArgumentParser(description='クソカスアチーブシミュレーション（特殊操作対応・最適経路限定変換・足切りあり）')
    parser.add_argument('mode', type=int, choices=[1, 2], help='実行モード: 1=回数指定, 2=成功回数指定')
    parser.add_argument('count', type=int, help='モード1: 試行回数, モード2: 目標成功回数')
    
    args = parser.parse_args()
    
    # バリデーション
    if args.count <= 0:
        print("エラー: 回数は正の整数である必要があります")
        return
    
    # シミュレーション実行
    simulation = EnhancedSugorokuSimulation()
    if args.mode == 1:
        # モード1: 回数指定
        probability, results, paths, node_types_records, expected_values_records, path_details_records, first_node_decisions, success_times = simulation.run_simulation_by_trials(args.count)
    else:
        # モード2: 成功回数指定
        probability, results, paths, node_types_records, expected_values_records, path_details_records, first_node_decisions, success_times = simulation.run_simulation_by_successes(args.count)
    
    simulation.analyze_results(results, paths, node_types_records, expected_values_records, path_details_records, first_node_decisions, success_times)
    simulation.emit_html_report(results, success_times=success_times)

if __name__ == "__main__":
    # コマンドライン引数がない場合のデフォルト実行
    import sys
    if len(sys.argv) == 1:
        print("使用例:")
        print("  python simulation2.py 1 10000    # モード1: 10000回試行")
        print("  python simulation2.py 2 100      # モード2: 100回成功まで")
        print()
        cutoff_desc = ", ".join([f"{step}マス目<{battles}バトル" for step, battles in GameConfig.CUTOFF_RULES])
        print(f"デフォルトで モード1・1000回試行、閾値{GameConfig.FIXED_THRESHOLD}、足切り({cutoff_desc})ありで実行します...")
        
        simulation = EnhancedSugorokuSimulation()
        probability, results, paths, node_types_records, expected_values_records, path_details_records, first_node_decisions, success_times = simulation.run_simulation_by_trials(1000)
        simulation.analyze_results(results, paths, node_types_records, expected_values_records, path_details_records, first_node_decisions, success_times)
        simulation.emit_html_report(results, success_times=success_times)
    else:
        main()