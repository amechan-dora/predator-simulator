"""結果集計・CSV/Mermaid出力 - シミュレーション結果の分析と可視化"""

from collections import defaultdict
from typing import Dict, List, Tuple

from config import GameConfig


class AnalyzerMixin:
    """シミュレーション結果の分析・表示・CSV/Mermaid出力に関するMixin"""

    def analyze_results(self, results: List[int], paths: List[List[str]], node_types_records: List[Dict[str, str]],
                        expected_values_records: List[Dict[str, float]], path_details_records: List[List[Dict]],
                        first_node_decisions: Dict[str, Dict] = None, success_times: List[int] = None):
        """結果を分析して統計情報を表示"""
        success_count = sum(1 for r in results if r >= GameConfig.FIXED_THRESHOLD)
        probability = success_count / len(results) if results else 0

        print("\n" + "=" * 60)
        print("シミュレーション結果（特殊操作対応・最適経路限定変換・足切りあり）")
        print("=" * 60)
        print(f"総試行回数: {len(results):,} (足切り除く有効試行)")
        print(f"閾値: {GameConfig.FIXED_THRESHOLD}")
        cutoff_desc = ", ".join([f"{step}マス目<{battles}バトル" for step, battles in GameConfig.CUTOFF_RULES])
        print(f"足切りライン: {cutoff_desc}")
        print(f"成功回数: {success_count:,}")
        print(f"成功確率: {probability:.6f} ({probability*100:.4f}%)")
        print()
        print("統計情報:")
        print(f"  平均値: {sum(results)/len(results):.2f}")
        print(f"  最小値: {min(results)}")
        print(f"  最大値: {max(results)}")
        print(f"  中央値: {sorted(results)[len(results)//2]}")

        # 経路長の統計
        path_lengths = [len(path) for path in paths]
        print(f"  平均経路長: {sum(path_lengths)/len(path_lengths):.2f}")
        print(f"  最短経路長: {min(path_lengths)}")
        print(f"  最長経路長: {max(path_lengths)}")

        # 時間統計
        if success_times:
            success_times_minutes = [time / 60.0 for time in success_times]
            average_time_to_success = sum(success_times_minutes) / len(success_times_minutes)
            print(f"\nクリア時間統計:")
            print(f"  クリア成功回数: {len(success_times)}回")
            print(f"  クリアまでの平均時間: {average_time_to_success:.1f}分")
            if len(success_times) > 1:
                min_time = min(success_times_minutes)
                max_time = max(success_times_minutes)
                print(f"  最短クリア時間: {min_time:.1f}分")
                print(f"  最長クリア時間: {max_time:.1f}分")

        # ノードタイプの使用頻度統計
        type_count = defaultdict(int)
        for node_types_dict in node_types_records:
            for node, node_type in node_types_dict.items():
                if node_type != 'special':
                    type_count[node_type] += 1

        total_regular_nodes = sum(type_count.values())
        if total_regular_nodes > 0:
            print("\nノードタイプ使用統計:")
            for node_type in sorted(type_count.keys()):
                count = type_count[node_type]
                percentage = (count / total_regular_nodes) * 100
                expected_val = GameConfig.NODE_TYPE_CONFIGS[node_type]['expected_value']
                print(f"  {node_type}: {count:,}回 ({percentage:.1f}%) - 期待値: {expected_val:.2f}")

        # サンプル経路の表示
        if paths and path_details_records:
            sample_path = paths[0]
            sample_result = results[0]
            sample_path_details = path_details_records[0]

            print(f"\nサンプル経路（試行1）:")
            self._display_path_details_enhanced(sample_path_details, sample_result)

            # 最高報酬の試行の結果表示
            if self.saved_best_trial and 'total_value' in self.saved_best_trial:
                best_data = self.saved_best_trial
                print(f"\n最高報酬の試行（試行{best_data['trial_number']}）:")
                print(f"  報酬: {best_data['total_value']} (最初の試行: {sample_result})")

                if 'path_details' in best_data:
                    self._display_path_details_enhanced(best_data['path_details'], best_data['total_value'])

        # バトル数分布統計
        if results:
            print(f"\nバトル数分布統計:")
            battle_count_freq = defaultdict(int)
            for result in results:
                battle_count_freq[result] += 1

            sorted_counts = sorted(battle_count_freq.items())
            print(f"  最小バトル数: {sorted_counts[0][0]} ({sorted_counts[0][1]}回)")
            print(f"  最大バトル数: {sorted_counts[-1][0]} ({sorted_counts[-1][1]}回)")

            top_frequent = sorted(sorted_counts, key=lambda x: x[1], reverse=True)[:5]
            print(f"  頻度上位5位:")
            for i, (battle_count, frequency) in enumerate(top_frequent, 1):
                percentage = (frequency / len(results)) * 100
                print(f"    {i}位: {battle_count}バトル ({frequency}回, {percentage:.2f}%)")

        # 特殊操作設定の表示
        print(f"\n特殊操作設定:")
        print(f"  規定ダイス: 成功率 {GameConfig.REGULAR_DICE_SUCCESS_RATE:.3f} (各マスで自動実行)")
        print(f"  ダイス振り直し: {GameConfig.INITIAL_DICE_REROLLS}回 (成功率: {GameConfig.REROLL_DICE_SUCCESS_RATE:.3f})")
        print(f"  チート: {GameConfig.INITIAL_CHEAT_COUNT}回 (確実な改善)")
        print(f"  改善閾値: {GameConfig.IMPROVEMENT_THRESHOLD} (この値未満のノードを改善対象とする)")
        print(f"  改善戦略: 最適経路上のノードのみ、距離優先（近いノードから順に改善）")
        print(f"  変換対象: 最適経路上のノードのみ（経路から逸れたノードは変換しない）")

        # ノードタイプの期待値情報
        print(f"\nノードタイプ設定:")
        for node_type, info in GameConfig.NODE_TYPE_CONFIGS.items():
            print(f"  {node_type}: 期待値 {info['expected_value']:.2f}")
            probs_str = ', '.join([f"value={v}:{p*100:.0f}%"
                                   for v, p in zip(info['values'], info['probabilities'])])
            print(f"    確率分布: {probs_str}")

        # クリア率分析表の生成と保存
        print(f"\nクリア率分析表を生成中...")
        self.save_clearance_analysis_csv()
        # 詳細分析CSV出力
        print(f"\n詳細分析表を生成中...")
        self.save_all_analysis_csv()

    def _display_path_details_enhanced(self, path_details: List[Dict], total_value: int):
        """経路の詳細情報を強化表示（バトル回数情報含む）"""
        print(f"  最終合計バトル数: {total_value}")
        print(f"  経路長: {len(path_details)}ノード")

        conversion_count = sum(1 for detail in path_details if detail.get('was_converted', False))
        if conversion_count > 0:
            print(f"  特殊操作変換: {conversion_count}ノード（最適経路上のみ）")

        print(f"\n  詳細経路:")
        for i, detail in enumerate(path_details):
            node = detail['node']
            node_type = detail['node_type']
            value_gained = detail['value_gained']
            cumulative = detail['cumulative_battles']
            was_converted = detail.get('was_converted', False)

            conversion_info = ""
            if was_converted:
                original_type = detail.get('original_type', 'unknown')
                conversion_info = f" ★{original_type}→{node_type}★"

            print(f"    {i+1:2d}. {node}({node_type}){conversion_info}: 獲得+{value_gained}, 累計={cumulative}")

        # エリア別集計
        print(f"\n  エリア別集計:")
        area_stats = {1: {'nodes': [], 'battles': 0, 'conversions': 0},
                      2: {'nodes': [], 'battles': 0, 'conversions': 0},
                      3: {'nodes': [], 'battles': 0, 'conversions': 0}}

        for detail in path_details:
            node = detail['node']
            value_gained = detail['value_gained']
            was_converted = detail.get('was_converted', False)

            if node == "S" or (node.startswith('A') and node != "AG"):
                area = 1
            elif node.startswith('B') and node not in ["BG"]:
                area = 2
            elif node.startswith('C') and node not in ["CG"]:
                area = 3
            else:
                continue  # 特別ノード（AG, BG, CG等）はスキップ

            area_stats[area]['nodes'].append(node)
            area_stats[area]['battles'] += value_gained
            if was_converted:
                area_stats[area]['conversions'] += 1

        for area in [1, 2, 3]:
            stats = area_stats[area]
            if stats['nodes']:
                conversion_text = f", 変換: {stats['conversions']}個" if stats['conversions'] > 0 else ""
                print(f"    エリア{area}: {len(stats['nodes'])}ノード通過, バトル計{stats['battles']}{conversion_text}")

    def _get_display_node_name_and_type(self, node: str) -> Tuple[str, str]:
        """ノードの表示名とタイプを取得"""
        if node == "S":
            return "Start", "special"
        elif node == "AG":
            return "Area1", "ボス"
        elif node == "BT":
            return "Area2", "checkpoint"
        elif node == "BG":
            return "Area2", "ボス"
        elif node == "CT":
            return "Area3", "checkpoint"
        elif node == "CG":
            return "Area3", "ボス"
        else:
            return node, "normal"

    def _get_japanese_node_type(self, node_type: str) -> str:
        """ノードタイプを日本語表記に変換"""
        type_translations = {
            'battle': 'バトル',
            'w_battle': '蟲バトル',
            'seiei': '精鋭',
            'warm_event': '蟲イベント',
            'event': 'イベント',
            'bonus': 'ボーナス',
            'shop': 'ショップ',
            'challenge': '挑戦',
            'void': '虚無',
            'special': '特殊マス',
            'Boss': 'ボス',
            'checkpoint': 'checkpoint'
        }
        return type_translations.get(node_type, node_type)

    def generate_mermaid_graph_from_snapshot(self, snapshot: Dict, trial_name: str = "trial") -> str:
        """スナップショットからMermaidグラフを生成"""
        mermaid_lines = ["```mermaid", "graph TD"]

        initial_types = snapshot['initial_node_types']
        final_types = snapshot['final_node_types']
        conversion_logs = snapshot['conversion_logs']
        player_action_logs = snapshot['player_action_logs']
        path = snapshot.get('path', [])
        path_details = snapshot.get('path_details', [])

        # 経路上のノード詳細情報をマップ化
        path_node_info = {}
        for detail in path_details:
            node = detail['node']
            path_node_info[node] = {
                'value_gained': detail['value_gained'],
                'cumulative': detail['cumulative_battles'],
                'dice_remaining': detail.get('dice_remaining', 0),
                'cheat_remaining': detail.get('cheat_remaining', 0)
            }

        # ノードタイプ別の色定義
        node_colors = {
            'battle': '#e67e7e',
            'w_battle': '#a569bd',
            'seiei': '#f7b733',
            'warm_event': '#d1a3ff',
            'event': '#58d68d',
            'bonus': '#f4d03f',
            'shop': '#ec7063',
            'challenge': '#5d6d7e',
            'void': '#d5dbdb',
            'special': '#aab7b8',
            'ボス': '#cd6155',
            'checkpoint': '#48c9b0'
        }

        traveled_nodes = set(path)

        for node in self.graph.keys():
            display_name, node_category = self._get_display_node_name_and_type(node)

            if node_category == "normal":
                initial_type = initial_types.get(node, self._get_special_node_type(node))
                final_type = final_types.get(node, initial_type)
                color = node_colors.get(final_type, '#cccccc')
                display_type = self._get_japanese_node_type(final_type)
            else:
                color = node_colors.get(node_category, '#cccccc')
                display_type = self._get_japanese_node_type(node_category)

            if node in traveled_nodes:
                node_text_parts = [f"{display_name}：{display_type}"]

                if node in path_node_info:
                    info = path_node_info[node]
                    resource_info = ""
                    if 'dice_remaining' in info and 'cheat_remaining' in info:
                        resource_info = f" (D:{info['dice_remaining']} C:{info['cheat_remaining']})"
                    node_text_parts.append(f"<br/>獲得：{info['value_gained']} 累計：{info['cumulative']}{resource_info}")

                if node in conversion_logs:
                    original_log = conversion_logs[node]
                    if '→' in original_log:
                        from_type, to_type = original_log.split('→')
                        japanese_log = f"{self._get_japanese_node_type(from_type)}→{self._get_japanese_node_type(to_type)}"
                        node_text_parts.append(f"<br/>{japanese_log}")
                    else:
                        node_text_parts.append(f"<br/>{original_log}")

                if node in player_action_logs:
                    for action_log in player_action_logs[node]:
                        node_text_parts.append(f"<br/>{action_log}")

                node_text = "".join(node_text_parts)

                mermaid_lines.append(f'    {node}["{node_text}"]')
                mermaid_lines.append(f'    style {node} fill:{color},stroke:#ff0000,stroke-width:4px')
            else:
                if node_category == "normal":
                    initial_type = initial_types.get(node, self._get_special_node_type(node))
                    final_type = final_types.get(node, initial_type)
                    if initial_type != final_type:
                        japanese_initial = self._get_japanese_node_type(initial_type)
                        japanese_final = self._get_japanese_node_type(final_type)
                        node_text = f"{display_name}：{japanese_initial}→{japanese_final}"
                    else:
                        japanese_type = self._get_japanese_node_type(final_type)
                        node_text = f"{display_name}：{japanese_type}"
                else:
                    node_text = f"{display_name}：{display_type}"

                mermaid_lines.append(f'    {node}["{node_text}"]')
                mermaid_lines.append(f'    style {node} fill:{color}')

        # エッジの定義
        for node, connections in self.graph.items():
            for connected_node in connections:
                if node != connected_node:  # 自己参照を除外
                    if node in traveled_nodes and connected_node in traveled_nodes:
                        try:
                            node_index = path.index(node)
                            connected_index = path.index(connected_node)
                            if connected_index == node_index + 1:
                                mermaid_lines.append(f'    {node} ==> {connected_node}')
                                mermaid_lines.append(f'    linkStyle {len([l for l in mermaid_lines if "==>" in l or "-->" in l]) - 1} stroke:#ff0000,stroke-width:4px')
                            else:
                                mermaid_lines.append(f'    {node} --> {connected_node}')
                        except ValueError:
                            mermaid_lines.append(f'    {node} --> {connected_node}')
                    else:
                        mermaid_lines.append(f'    {node} --> {connected_node}')

        mermaid_lines.append("```")
        return '\n'.join(mermaid_lines)

    def _get_special_node_type(self, node: str) -> str:
        """特別ノードのタイプを取得"""
        if node == self.start_node or node in self.goal_nodes or node in self.checkpoint_nodes:
            return 'special'
        return 'battle'

    def generate_battle_count_chart(self, results: List[int]) -> str:
        """バトル数分布の棒グラフをMermaidで生成"""
        battle_count_freq = defaultdict(int)
        for result in results:
            battle_count_freq[result] += 1

        sorted_counts = sorted(battle_count_freq.items())

        mermaid_lines = ["```mermaid", "xychart-beta"]
        mermaid_lines.append(f"    title \"バトル数分布 (試行回数: {len(results):,}回)\"")
        mermaid_lines.append("    x-axis [" + ", ".join([f"\"{count}\"" for count, _ in sorted_counts]) + "]")
        mermaid_lines.append("    y-axis \"試行回数\" 0 --> " + str(max(battle_count_freq.values())))

        frequencies = [freq for _, freq in sorted_counts]
        mermaid_lines.append("    bar [" + ", ".join(map(str, frequencies)) + "]")

        mermaid_lines.append("```")
        return '\n'.join(mermaid_lines)

    def save_mermaid_file(self, mermaid_content: str, filename: str):
        """Mermaidファイルを保存"""
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(mermaid_content)
            print(f"Mermaidグラフを保存しました: {filename}")
        except Exception as e:
            print(f"ファイル保存エラー: {e}")

    def generate_clearance_rate_analysis(self) -> str:
        """クリア率分析表をCSV形式で生成"""
        data_dict = defaultdict(list)

        for step, battle_count, cleared in self.clearance_analysis_data:
            data_dict[(step, battle_count)].append(cleared)

        clearance_rates = {}
        for (step, battle_count), cleared_list in data_dict.items():
            if cleared_list:
                success_count = sum(cleared_list)
                total_count = len(cleared_list)
                success_rate = success_count / total_count
                clearance_rates[(step, battle_count)] = (success_rate, total_count)

        csv_lines = []

        header = ["マス数/戦闘回数"] + [str(i) for i in range(1, GameConfig.MAX_STEP_FOR_ANALYSIS + 1)]
        csv_lines.append(",".join(header))

        for battle_count in range(0, GameConfig.MAX_BATTLE_FOR_ANALYSIS + 1):
            row = [str(battle_count)]
            for step in range(1, GameConfig.MAX_STEP_FOR_ANALYSIS + 1):
                if (step, battle_count) in clearance_rates:
                    rate, count = clearance_rates[(step, battle_count)]
                    if count < 10:
                        cell_value = f"{rate*100:.2f}%({count})"
                    else:
                        cell_value = f"{rate*100:.2f}%"
                else:
                    cell_value = "-"
                row.append(cell_value)
            csv_lines.append(",".join(row))

        return "\n".join(csv_lines)

    def save_clearance_analysis_csv(self, filename: str = "clearance_rate_analysis.csv"):
        """クリア率分析をCSVファイルに保存"""
        try:
            csv_content = self.generate_clearance_rate_analysis()
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(csv_content)
            print(f"クリア率分析表を保存しました: {filename}")

            total_data_points = len(self.clearance_analysis_data)
            unique_combinations = len(set((step, battle) for step, battle, _ in self.clearance_analysis_data))

            print(f"分析データ統計:")
            print(f"  総データポイント数: {total_data_points:,}")
            print(f"  ユニークな(マス数,戦闘回数)組み合わせ: {unique_combinations:,}")
            print(f"  分析範囲: マス数1-{GameConfig.MAX_STEP_FOR_ANALYSIS}, 戦闘回数0-{GameConfig.MAX_BATTLE_FOR_ANALYSIS}")

        except Exception as e:
            print(f"CSVファイル保存エラー: {e}")

    def generate_reach_rate_analysis(self, data_list: List[Tuple[int, int]], title_suffix: str) -> str:
        """到達率分析表をCSV形式で生成"""
        data_count = defaultdict(int)
        step_totals = defaultdict(int)

        for step, battle_count in data_list:
            data_count[(step, battle_count)] += 1
            step_totals[step] += 1

        csv_lines = []

        header = [f"マス数/戦闘回数{title_suffix}"] + [str(i) for i in range(1, GameConfig.MAX_STEP_FOR_ANALYSIS + 1)]
        csv_lines.append(",".join(header))

        for battle_count in range(0, GameConfig.MAX_BATTLE_FOR_ANALYSIS + 1):
            row = [str(battle_count)]
            for step in range(1, GameConfig.MAX_STEP_FOR_ANALYSIS + 1):
                if step in step_totals and step_totals[step] > 0:
                    count = data_count.get((step, battle_count), 0)
                    if count > 0:
                        rate = count / step_totals[step]
                        cell_value = f"{rate*100:.2f}%"
                    else:
                        cell_value = "-"
                else:
                    cell_value = "-"
                row.append(cell_value)
            csv_lines.append(",".join(row))

        return "\n".join(csv_lines)

    def generate_cutoff_effect_analysis(self) -> str:
        """足切り効果分析表をCSV形式で生成"""
        all_data_count = defaultdict(int)
        all_step_totals = defaultdict(int)

        for step, battle_count in self.all_trials_analysis_data:
            all_data_count[(step, battle_count)] += 1
            all_step_totals[step] += 1

        clear_data_count = defaultdict(int)
        clear_step_totals = defaultdict(int)

        for step, battle_count in self.clear_trials_analysis_data:
            clear_data_count[(step, battle_count)] += 1
            clear_step_totals[step] += 1

        # 総経過時間を計算
        total_time = self.cutoff_time_analysis['no_cutoff_time']
        for cutoff_time in self.cutoff_time_analysis['cutoff_times'].values():
            total_time += cutoff_time

        csv_lines = []

        header = ["足切り設定/時間短縮率"] + [f"{step}マス目" for step in range(1, GameConfig.MAX_STEP_FOR_ANALYSIS + 1)]
        csv_lines.append(",".join(header))

        for battle_count in range(0, GameConfig.MAX_BATTLE_FOR_ANALYSIS + 1):
            row = [f"{battle_count + 1}回未満"]

            for step in range(1, GameConfig.MAX_STEP_FOR_ANALYSIS + 1):
                if step in all_step_totals and all_step_totals[step] > 0:
                    cutoff_trials = sum(all_data_count.get((step, bc), 0) for bc in range(0, battle_count + 1))
                    cutoff_rate_all = cutoff_trials / all_step_totals[step]
                else:
                    row.append("-")
                    continue

                if step in clear_step_totals and clear_step_totals[step] > 0:
                    cutoff_clear_trials = sum(clear_data_count.get((step, bc), 0) for bc in range(0, battle_count + 1))
                    cutoff_rate_clear = cutoff_clear_trials / clear_step_totals[step]
                else:
                    cutoff_rate_clear = 0

                if cutoff_rate_all > 0.01 and (1 - cutoff_rate_clear) > 0 and total_time > 0:
                    # 分母の +1 は試行間クールタイム（TIME_PER_NODE_SECONDS 1回分）
                    no_cutoff_reduction = (self.cutoff_time_analysis['no_cutoff_time'] / total_time) * cutoff_rate_all * ((28 - step) / 29)

                    cutoff_reductions = 0
                    for cutoff_index, cutoff_time in self.cutoff_time_analysis['cutoff_times'].items():
                        if cutoff_index < len(GameConfig.CUTOFF_RULES):
                            cutoff_step, _ = GameConfig.CUTOFF_RULES[cutoff_index]
                            if cutoff_step > step:
                                cutoff_step_reduction = (cutoff_time / total_time) * cutoff_rate_all * ((cutoff_step - step) / (cutoff_step + 1))
                                cutoff_reductions += cutoff_step_reduction

                    time_factor = 1 - no_cutoff_reduction - cutoff_reductions
                    success_factor = 1 / (1 - cutoff_rate_clear)
                    time_reduction_rate = time_factor * success_factor

                    if time_reduction_rate > 0:
                        cell_value = f"{time_reduction_rate * 100:.2f}%"
                    else:
                        cell_value = "-"
                else:
                    cell_value = "-"

                row.append(cell_value)

            csv_lines.append(",".join(row))

        return "\n".join(csv_lines)

    def save_all_analysis_csv(self):
        """全ての分析CSVファイルを保存"""
        try:
            # ①全試行の到達率
            all_trials_csv = self.generate_reach_rate_analysis(self.all_trials_analysis_data, "(全試行)")
            with open("reach_rate_all_trials.csv", 'w', encoding='utf-8') as f:
                f.write(all_trials_csv)
            print(f"全試行到達率分析表を保存しました: reach_rate_all_trials.csv")

            # ②クリア試行の到達率
            clear_trials_csv = self.generate_reach_rate_analysis(self.clear_trials_analysis_data, "(クリア試行)")
            with open("reach_rate_clear_trials.csv", 'w', encoding='utf-8') as f:
                f.write(clear_trials_csv)
            print(f"クリア試行到達率分析表を保存しました: reach_rate_clear_trials.csv")

            # ③足切り効果分析
            cutoff_effect_csv = self.generate_cutoff_effect_analysis()
            with open("cutoff_effect_analysis.csv", 'w', encoding='utf-8') as f:
                f.write(cutoff_effect_csv)
            print(f"足切り効果分析表を保存しました: cutoff_effect_analysis.csv")

            print(f"分析データ統計:")
            print(f"  全試行データポイント数: {len(self.all_trials_analysis_data):,}")
            print(f"  クリア試行データポイント数: {len(self.clear_trials_analysis_data):,}")

        except Exception as e:
            print(f"分析CSVファイル保存エラー: {e}")
