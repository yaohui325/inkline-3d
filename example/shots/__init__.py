"""镜头清单。ORDER 是全片的镜头顺序（../engine/run.py film、assemble.py、check.py 都按它拼）。
每个镜头的段和帧数写在镜头文件自己的 SEG / OFF / FRAMES 里，来源是 storyboard/data.py 的 SEGS[*]['shots']。"""
ORDER = ['ET', 'E1A', 'E1B', 'E1C', 'E1D']
