from auto_everything.audio_ import Audio
from auto_everything.additional.reduce_noise_fft_module import my_reduce_noise_function

audio = Audio()
a_audio = audio.read_wav_file("/home/yingshaoxo/Downloads/a_talk.wav")
a_audio = a_audio.normalize()
a_audio.raw_data[0] = my_reduce_noise_function(a_audio.raw_data[0])
a_audio = a_audio.reduce_noise_by_subtraction(use_global_value=True, global_value=0.002)
a_audio.save_to_file("/home/yingshaoxo/Downloads/no_noise_talk.wav")

