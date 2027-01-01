# -*- coding: utf-8 -*-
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

def get_main_frequency(audio_data, sr):
    # this works best for piano sound
    # audio_data: read_wav 返回的采样列表（-1~1 浮点）
    # sr: 采样率，read_wav 的第二个返回值
    L = len(audio_data)
    if L < 2:
        return 0.0
    # FFT 长度补到 2 的幂（你的 fft 只支持这种长度）
    n = 1
    while n < L:
        n *= 2
    # Hann 窗，减少频谱泄漏；末尾补零到 n
    buf = [audio_data[i] * (0.5 - 0.5 * math.cos(2 * math.pi * i / (L - 1)))
           for i in range(L)]
    buf += [0.0] * (n - L)

    X = fft(buf)
    # 跳过第 0 个点（直流），只看 0 ~ n/2 之间的频点
    mags = [abs(X[k]) for k in range(1, n // 2)]
    peak = max(range(len(mags)), key=lambda i: mags[i]) + 1
    return peak * sr / n

def my_get_main_frequency_function(input_audio_data, max_value=32768.0, sample_rate=8000):
    audio_list = [v / max_value for v in input_audio_data]
    return get_main_frequency(audio_list, sample_rate)

def frequency_to_midi(f):
    return round(69 + 12 * math.log2(f / 440.0))
def frequency_to_simple_music_note(f, root=84, scale=(0, 2, 4, 5, 7, 9, 11, 12)):
    m = frequency_to_midi(f)
    candidates = [root + s for s in scale]
    diffs = [abs(m-c) for c in candidates]
    result = diffs.index(min(diffs))
    if result == 0:
        result = 1
    return result

def my_get_music_note_function(input_audio_data, max_value=32768.0, sample_rate=8000):
    a_frequency = my_get_main_frequency_function(input_audio_data, max_value, sample_rate)
    return frequency_to_simple_music_note(a_frequency)


def hz_to_mel(f):
    return 2595 * math.log10(1 + f / 700.0)
def mel_to_hz(m):
    return 700 * (10 ** (m / 2595.0) - 1)
def mel_filterbank(n_filters, n_fft, sr, fmin=0.0, fmax=None):
    if fmax is None:
        fmax = sr / 2.0
    m_lo, m_hi = hz_to_mel(fmin), hz_to_mel(fmax)
    mels = [m_lo + (m_hi - m_lo) * i / (n_filters + 1) for i in range(n_filters + 2)]
    bins = [int(math.floor((n_fft + 1) * mel_to_hz(m) / sr)) for m in mels]

    fb = []
    for m in range(1, n_filters + 1):
        row = [0.0] * (n_fft // 2 + 1)
        l, c, r = bins[m - 1], bins[m], bins[m + 1]
        for k in range(l, c):
            if c != l:
                row[k] = (k - l) / float(c - l)
        for k in range(c, r):
            if r != c:
                row[k] = (r - k) / float(r - c)
        fb.append(row)
    return fb
def dct2(x, n_out):
    N = len(x)
    return [sum(x[n] * math.cos(math.pi * k * (2 * n + 1) / (2.0 * N))
                for n in range(N)) for k in range(n_out)]
def mfcc(x, sr, n_fft=256, hop=128, n_filters=26, n_mfcc=13):
    # 预加重
    y = [x[0]] + [x[i] - 0.97 * x[i - 1] for i in range(1, len(x))]
    # Hamming 窗
    win = [0.54 - 0.46 * math.cos(2 * math.pi * i / (n_fft - 1)) for i in range(n_fft)]
    fb = mel_filterbank(n_filters, n_fft, sr)

    frames = []
    for s in range(0, len(y) - n_fft + 1, hop):
        X = fft([y[s + i] * win[i] for i in range(n_fft)])
        power = [abs(X[k]) ** 2 / n_fft for k in range(n_fft // 2 + 1)]
        logmel = []
        for row in fb:
            e = sum(p * w for p, w in zip(power, row))
            logmel.append(math.log(e + 1e-10))
        frames.append(dct2(logmel, n_mfcc))
    return frames

def mfcc_vector(x, sr):
    #why i found this not working, do not have accuracy?
    frames = mfcc(x, sr)
    n = len(frames)
    dim = len(frames[0])
    mean = [sum(f[i] for f in frames) / n for i in range(dim)]
    std = [math.sqrt(sum((f[i] - mean[i]) ** 2 for f in frames) / n)
           for i in range(dim)]
    return mean + std  # 固定 26 维
def cosine_sim(a, b):
    dot = sum(p * q for p, q in zip(a, b))
    na = math.sqrt(sum(p * p for p in a))
    nb = math.sqrt(sum(q * q for q in b))
    return dot / (na * nb + 1e-12)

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
