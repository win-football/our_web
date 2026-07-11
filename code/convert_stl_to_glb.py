import os
import sys
import trimesh

src_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "robot_meshes")
dst_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "robot_meshes_glb")
os.makedirs(dst_dir, exist_ok=True)

stl_files = [f for f in os.listdir(src_dir) if f.lower().endswith('.stl')]

for i, fname in enumerate(sorted(stl_files)):
    src_path = os.path.join(src_dir, fname)
    dst_path = os.path.join(dst_dir, fname.replace('.STL', '.glb').replace('.stl', '.glb'))

    if os.path.exists(dst_path):
        print(f"[{i+1}/{len(stl_files)}] 跳过 (已存在): {fname}")
        continue

    try:
        mesh = trimesh.load(src_path, force='mesh')
        mesh.export(dst_path, file_type='glb')
        size_mb = os.path.getsize(dst_path) / (1024 * 1024)
        orig_mb = os.path.getsize(src_path) / (1024 * 1024)
        ratio = (1 - size_mb / orig_mb) * 100 if orig_mb > 0 else 0
        print(f"[{i+1}/{len(stl_files)}] {fname} -> {os.path.basename(dst_path)}  "
              f"({orig_mb:.1f}MB -> {size_mb:.2f}MB, 压缩 {ratio:.0f}%)")
    except Exception as e:
        print(f"[{i+1}/{len(stl_files)}] 失败: {fname}: {e}")

print("\n完成!")
