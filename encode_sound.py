import base64
sound_file_name = 'Sound.mp3'
output_file_name = 'sound_data.py'
try:
    with open(sound_file_name, 'rb') as f:
        encoded_data = base64.b64encode(f.read())
    with open(output_file_name, 'w') as f:
        f.write(f'SOUND_DATA_BASE64 = {encoded_data}\n')
    print(f"成功！声音数据已保存到 '{output_file_name}'。")
except Exception as e:
    print(f"错误: {e}")