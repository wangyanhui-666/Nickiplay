""""
谱面解析，挑选符合要求的谱面
"""

import os, zipfile

#解析.osu文件，返回字典和所有行

def parse_osu_file(filepath):

    #根据文件途径，打开文件，并读取内容
    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.read().split('\n')
    #字典信息
    info = {
        'title': '', 'artist': '', 'creator': '', 'version': '',
        'audio': '', 'mode': 0, 'cs': 4, 'slider_mul': 1.4,
        'timing_points': [],
    }
    #记录解析的节点
    section = None
    #逐行解析
    for line_raw in lines:
        line = line_raw.strip()
        if not line or line.startswith('//'):
            continue
            #查找行为标题，把标题留下，[]删去
        if line.startswith('['):
            section = line[1:-1]
            continue
        if not section:
            continue
        #行解析完毕以后，解析节点
        try:
            if section == 'General':
                if line.startswith('Mode:'):
                    info['mode'] = int(line.split(':')[1])
                elif line.startswith('AudioFilename:'):
                    info['audio'] = line.split(':', 1)[1].strip()
            elif section == 'Metadata':
                if line.startswith('Title:'):
                    info['title'] = line.split(':', 1)[1].strip()
                elif line.startswith('Artist:'):
                    info['artist'] = line.split(':', 1)[1].strip()
                elif line.startswith('Creator:'):
                    info['creator'] = line.split(':', 1)[1].strip()
                elif line.startswith('Version:'):
                    info['version'] = line.split(':', 1)[1].strip()
            elif section == 'Difficulty':
                if 'CircleSize' in line:
                    info['cs'] = float(line.split(':')[1])
                elif 'SliderMultiplier' in line:
                    info['slider_mul'] = float(line.split(':')[1])
            elif section == 'TimingPoints':
                parts = line.split(',')
                info['timing_points'].append((float(parts[0]), float(parts[1])))#parts[0]为时延，parts[1]为BPM
        except:
            pass

    return info, lines


#规范时化 timing_points
def get_timing_info(timing_points, t):

    bl, sv_mul = 500.0, 1.0
    #遍历timing_points
    for tp_t, tp_bl in timing_points:
        if tp_t <= t:
            if tp_bl >= 0:  #红线，BPM=120
                bl = tp_bl
            else:
                """
                tp_bl=-100,sv_mal=1.0
                tp_bl=-50,sv_mal=2.0
                tp_bl=-200,sv_mal=0.5
                """
                sv_mul = -100.0 / tp_bl
    return bl, sv_mul

#规范model0的 notes
def convert_mode0_notes(lines, info):

    notes = []
    #HitObjects一般在列表末尾，以此来作为判断标准
    in_ho = False
    for line_raw in lines:
        line = line_raw.strip()
        if not line:
            continue
        if line == '[HitObjects]':
            in_ho = True
            continue
        if line.startswith('[') and in_ho: #在节内查找到了另一个标题，break
            break
        if not in_ho:
            continue

        #将行内容按照逗号分隔
        parts = line.split(',')
        if len(parts) < 5:
            continue

        x = int(parts[0])
        t = int(parts[2])#开始时间
        obj_type = int(parts[3])
        is_slider = obj_type & 2#按位与计算模式0，1，3
        is_spinner = obj_type & 8

        # x → 4K 列
        col = 0 if x < 128 else 1 if x < 256 else 2 if x < 384 else 3

        if is_spinner: #osu游戏里面的转盘notes转化
            end_t = int(parts[5]) if len(parts) >= 6 else t + 2000#转盘结束在第五个参数
            bl, _ = get_timing_info(info['timing_points'], t)
            beat = 60000 / bl if bl > 0 else 500
            step = max(int(beat / 2), 100) #每个音符的间隔
            for i, offset in enumerate(range(0, end_t - t, step)):
                spin_col = i % 4
                notes.append((t + offset, spin_col, False, t + offset))

        elif is_slider: #osu游戏里的滑条notes转化
            repeats = int(parts[6])
            pixel_len = float(parts[7])
            bl, sv_mul = get_timing_info(info['timing_points'], t)
            sv = 100.0 * info['slider_mul'] * sv_mul / bl
            if sv <= 0:
                sv = 0.5
            duration = int(pixel_len / sv * repeats)
            if duration > 5000:#hold的时间不能超过5秒
                duration = 2000
            notes.append((t, col, True, t + duration))

        elif obj_type & 1:  # circle
            notes.append((t, col, False, t))

    return notes


def convert_mode3_notes(lines, info):

    notes = []
    # mania 列数 = CircleSize
    src_cols = max(int(info['cs']), 1)

    in_ho = False
    for line_raw in lines:
        line = line_raw.strip()
        if not line:
            continue
        if line == '[HitObjects]':
            in_ho = True
            continue
        if line.startswith('[') and in_ho:
            break
        if not in_ho:
            continue

        parts = line.split(',')
        if len(parts) < 5:
            continue

        x = int(parts[0])
        t = int(parts[2])
        obj_type = int(parts[3])

        # mania 的 x 表示列: x = col * (512 / src_cols)
        src_col = min(int(x * src_cols / 512), src_cols - 1)
        # 转到 4K
        dest_col = min(int(src_col * 4 / src_cols), 3)

        is_hold = obj_type & 128  # mania 长按

        if is_hold:
            # 长按: parts[5] 格式 "endTime:something"
            try:
                end_str = parts[5]
                end_t = int(end_str.split(':')[0])
                notes.append((t, dest_col, True, end_t))
            except:
                notes.append((t, dest_col, False, t))
        else:
            notes.append((t, dest_col, False, t))

    return notes


#去重，时间间隔小于10ms
def deduplicate_notes(notes):

    if not notes:
        return notes
    notes.sort(key=lambda n: n[0])
    result = []
    last_time = {}
    for n in notes:
        t, col, hold, end = n
        if col in last_time and abs(t - last_time[col]) < 10:
            continue
        result.append(n)
        last_time[col] = t
    return result


#处理osz文件
def process_osz(filepath, cache_dir):#缓存目录

    songs = []

    try:
        with zipfile.ZipFile(filepath, 'r') as z:
            # 提取到缓存目录中
            os.makedirs(cache_dir, exist_ok=True)
            z.extractall(cache_dir)

            osu_files = [f for f in z.namelist() if f.endswith('.osu')]#找osu后缀的文件
            if not osu_files:
                return songs

            # 找到音频文件
            audio_file = ''
            for f in z.namelist():
                if f.lower().endswith('.mp3'):#找mp3后缀的文件
                    audio_file = os.path.join(cache_dir, f)
                    break

            difficulties = []

            for osu_path in osu_files:
                full_path = os.path.join(cache_dir, osu_path)#完整路径
                info, lines = parse_osu_file(full_path)

                mode = info['mode']
                version = info.get('version', '')

                if mode == 0:
                    notes = convert_mode0_notes(lines, info)
                elif mode == 3:
                    notes = convert_mode3_notes(lines, info)
                else:
                    continue  # 跳过 Mode 1 (taiko), 2 (ctb)

                notes = deduplicate_notes(notes)
                if len(notes) < 20:
                    continue

                difficulties.append({
                    'title': info['title'],
                    'artist': info['artist'],
                    'version': version,
                    'audio': audio_file,
                    'note_data': notes,
                    'song_len': max(notes[-1][0] + 3000, 120000),
                    'note_count': len(notes),
                    'mode': mode,
                })

        # 只保留最难的那个难度（按音符数）
        if difficulties:
            difficulties.sort(key=lambda d: -d['note_count'])#反向排序
            best = difficulties[0]
            print(f"    [+] {best['title'][:20]:20s} | {best['version'][:25]:25s} | Mode {best['mode']} | {best['note_count']} notes")
            songs.append(best)

            # 如果其他难度音符数接近（>80%），也保留
            for d in difficulties[1:]:
                if d['note_count'] >= best['note_count'] * 0.85 and d['mode'] == 0:
                    print(f"    [+] {d['version'][:25]:25s} | {d['note_count']} notes (alt)")
                    songs.append(d)

    except Exception as e:
        print(f"    [!] 处理失败: {e}")

    return songs


#扫描所有歌曲文件
def find_all_songs(music_dir):

    songs = []

    for fname in sorted(os.listdir(music_dir)):
        fpath = os.path.join(music_dir, fname)
        cache_dir = os.path.join(music_dir, '.cache_' + fname.replace('.osz', '').replace('.osu', ''))

        if fname.endswith('.osz'):
            print(f"\n[扫描] {fname}")
            results = process_osz(fpath, cache_dir)
            songs.extend(results)

        elif fname.endswith('.osu'):
            print(f"\n[扫描] {fname}")
            info, lines = parse_osu_file(fpath)
            mode = info['mode']
            if mode == 0:
                notes = convert_mode0_notes(lines, info)
            elif mode == 3:
                notes = convert_mode3_notes(lines, info)
            else:
                continue
            notes = deduplicate_notes(notes)
            if len(notes) >= 20:
                # 找音频
                audio_file = ''
                for ff in os.listdir(music_dir):
                    if ff.endswith('.mp3'):
                        audio_file = os.path.join(music_dir, ff)
                        break
                songs.append({
                    'title': info['title'],
                    'artist': info['artist'],
                    'version': info.get('version', ''),
                    'audio': audio_file,
                    'note_data': notes,
                    'song_len': max(notes[-1][0] + 3000, 120000),
                    'note_count': len(notes),
                    'mode': mode,
                })
                print(f"    [+] {info['title'][:25]:25s} | {info.get('version','')[:25]:25s} | Mode {mode} | {len(notes)} notes")

    return songs


#歌曲导出
def export_songs(songs, output_path):

    lines = ['# 自动生成的谱面数据 — 由 osu2key 转换', f'# 共 {len(songs)} 首歌曲', '', 'SONGS = [']

    for i, s in enumerate(songs):
        t = s['title'].replace("'", "\\'")
        #转义字符防止生成的.py文件错误
        a = s['artist'].replace("'", "\\'")
        v = s.get('version', '').replace("'", "\\'")
        ap = s.get('audio', '').replace('\\', '/')

        lines.append(f"    {{")
        lines.append(f"        'title': '{t}',")
        lines.append(f"        'artist': '{a}',")
        lines.append(f"        'version': '{v}',")
        lines.append(f"        'audio': r'{ap}',")
        lines.append(f"        'note_data': [")
        for n in s['note_data']:
            if n[2] and n[3] != n[0]:
                lines.append(f"            ({n[0]},{n[1]},True,{n[3]}),")
            else:
                lines.append(f"            ({n[0]},{n[1]}),")
        lines.append('        ],')
        lines.append(f"        'song_len': {s['song_len']},")
        lines.append(f"        'note_count': {s['note_count']},")
        lines.append(f"        'mode': {s.get('mode', 0)},")
        lines.append('    },')

    lines.append(']')

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    print(f"\n导出: {output_path} ({len(songs)} 首)")


def main():
    base = os.path.dirname(os.path.abspath(__file__))
    music_dir = os.path.join(base, 'music')

    if not os.path.exists(music_dir):
        print(f"music 目录不存在: {music_dir}")
        return

    print("=" * 50)
    print("osu2key — osu! 谱面 → 4K 键盘谱面 转换器")
    print("=" * 50)
    print(f"\n扫描: {music_dir}")

    songs = find_all_songs(music_dir)

    print(f"\n{'='*50}")
    print(f"共 {len(songs)} 首歌曲:")
    print(f"{'='*50}")
    for i, s in enumerate(songs):
        audio_ok = "[A]" if s.get('audio') and os.path.exists(s['audio']) else "[ ]"
        title = (s['title'] + ' - ' + s.get('version', '')).strip()[:42]
        print(f"  {i+1:2d}. {audio_ok} {title:42s} {s['note_count']:4d} notes")

    # 过滤：只保留 >= 550 个音符
    before = len(songs)
    songs = [s for s in songs if s['note_count'] >= 550]
    print(f"\n过滤: {before} → {len(songs)} 首 (去掉 < 550 notes 的谱面)")

    out = os.path.join(base, 'sd.py')
    export_songs(songs, out)
    print("完成！运行 python N.py 开始游戏。")


if __name__ == '__main__':
    main()
