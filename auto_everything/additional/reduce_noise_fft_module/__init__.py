#for this module, it is originally made by claude
#yingshaoxo: i could not understand the fft, so i did not modifying it.
import wave, struct, math, cmath, sys

N = 256
HOP = 128
WIN = [math.sin(math.pi * (i + 0.5) / N) for i in range(N)]

def read_wav(path):
    with wave.open(path, 'rb') as w:
        ch = w.getnchannels()
        sr = w.getframerate()
        raw = w.readframes(w.getnframes())
    s = struct.unpack('<%dh' % (len(raw) // 2), raw)
    if ch > 1:
        s = s[0::ch]
    return [v / 32768.0 for v in s], sr

def write_wav(path, x, sr):
    data = struct.pack('<%dh' % len(x), *[int(max(-1, min(1, v)) * 32767) for v in x])
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data)

def fft(a):
    n = len(a)
    if n == 1:
        return a[:]
    even = fft(a[0::2])
    odd = fft(a[1::2])
    out = [0j] * n
    for k in range(n // 2):
        t = cmath.exp(-2j * math.pi * k / n) * odd[k]
        out[k] = even[k] + t
        out[k + n // 2] = even[k] - t
    return out

def ifft(a):
    n = len(a)
    return [v.conjugate() / n for v in fft([v.conjugate() for v in a])]

def process_stft(x, process_frame):
    # 分帧加窗 -> FFT -> process_frame 处理 -> 逆 FFT -> 加窗重叠相加
    pad = [0.0] * N + x + [0.0] * N
    out = [0.0] * len(pad)
    for s in range(0, len(pad) - N + 1, HOP):
        X = fft([pad[s + i] * WIN[i] for i in range(N)])
        X = process_frame(X)
        y = ifft(X)
        for i in range(N):
            out[s + i] += y[i].real * WIN[i]
    return out[N:N + len(x)]

def wav_to_fft_then_back_to_wav(in_path, out_path):
    x, sr = read_wav(in_path)
    y = process_stft(x, lambda X: X)  # 不做任何处理，只测试 FFT 往返
    err = max(abs(a - b) for a, b in zip(x, y))
    print("最大误差: %.8f（16 位量化误差约 0.00003 以内为正常）" % err)
    write_wav(out_path, y, sr)

def denoise(x, sr, noise_sec=0.5, alpha=2, beta=0.00):
    """
    x: 采样数据（-1~1 浮点）
    sr: 采样率如8000
    noise_sec: 用开头多少秒作为噪声样本
    alpha: 过减系数
    beta: 增益下限（功率域），0.05 约等于 -13 dB
    """
    # 用开头 noise_sec 秒估计噪声功率谱

    n_frames = int(noise_sec * sr / HOP)
    psd = [0.0] * N
    count = 0
    for s in range(0, len(x) - N + 1, HOP):
        if count >= n_frames:
            break
        X = fft([x[s + i] * WIN[i] for i in range(N)])
        for k in range(N):
            psd[k] += abs(X[k]) ** 2
        count += 1
    psd = [p / count for p in psd]

    def process(X):
        for k in range(N):
            p = abs(X[k]) ** 2
            g = math.sqrt(max(1 - alpha * psd[k] / (p + 1e-12), beta))
            X[k] *= g
        return X

    return process_stft(x, process)

def complex_denoise(x, sr, noise_sec=0.5, alpha=2.0, beta=0.00, smooth=0.6):
    """
    x: 采样数据（-1~1 浮点）
    noise_sec: 用开头多少秒作为噪声样本
    beta: 增益下限（功率域），0.05 约等于 -13 dB
    smooth: 时间平滑系数，越大越稳定，残留音乐噪声越少
    """
    half = N // 2

    # 1. 从开头噪声段估计噪声功率谱（只取 0 到 half 的频点，其余对称）
    noise_frames = max(1, int(noise_sec * sr / HOP))
    noise_psd = [0.0] * (half + 1)
    count = 0
    for f in range(noise_frames):
        s = f * HOP
        if s + N > len(x):
            break
        X = fft([x[s + i] * WIN[i] for i in range(N)])
        for k in range(half + 1):
            noise_psd[k] += abs(X[k]) ** 2
        count += 1
    if count == 0:
        raise ValueError("音频太短，无法估计噪声")
    noise_psd = [p / count for p in noise_psd]

    # 2. 在前后补零，保证首尾都能被完整重建
    pad = [0.0] * N + x + [0.0] * N
    out = [0.0] * len(pad)
    prev_gain = [1.0] * (half + 1)
    nframes = (len(pad) - N) // HOP + 1

    for f in range(nframes):
        s = f * HOP
        X = fft([pad[s + i] * WIN[i] for i in range(N)])

        for k in range(half + 1):
            p = abs(X[k]) ** 2
            g_power = max(1.0 - alpha * noise_psd[k] / (p + 1e-12), beta)
            g = math.sqrt(g_power)
            g = smooth * prev_gain[k] + (1 - smooth) * g
            prev_gain[k] = g
            X[k] *= g
            if 0 < k < half:
                X[N - k] *= g  # 共轭对称，保证逆变换结果为实数

        y = ifft(X)
        for i in range(N):
            out[s + i] += y[i].real * WIN[i]

    # 3. 去掉前面补的零
    return out[N:N + len(x)]

def my_reduce_noise_function(input_audio_data, max_value=32768.0, sample_rate=8000):
    # a_audio = a_audio.range_map(-32767, 32767, -32767, 32767) #sound normalization
    audio_list = [v / max_value for v in input_audio_data]
    audio_result = complex_denoise(audio_list, sample_rate)
    audio_result = [int(v * max_value) for v in audio_result]
    return audio_result
    # a_audio = a_audio.reduce_noise_by_subtraction(use_global_value=True, global_value=0.001)

if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == 'test':
        wav_to_fft_then_back_to_wav(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 3:
        x, sr = read_wav(sys.argv[1])
        write_wav(sys.argv[2], complex_denoise(x, sr), sr)
        print("完成")
    else:
        print("降噪: python denoise.py input.wav output.wav")
        print("测试: python denoise.py test input.wav roundtrip.wav")
