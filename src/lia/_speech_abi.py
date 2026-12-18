"""ctypes layouts from sherpa-onnx v1.12.36 c-api.h (Apache-2.0, k2-fsa)."""

import ctypes as c

I, S, F, P = c.c_int32, c.c_char_p, c.c_float, c.POINTER(c.c_float)


class OfflineTtsVitsModelConfig(c.Structure):
    _fields_ = [
        ("model", S),
        ("lexicon", S),
        ("tokens", S),
        ("data_dir", S),
        ("noise_scale", F),
        ("noise_scale_w", F),
        ("length_scale", F),
        ("dict_dir", S),
    ]


class OfflineTtsMatchaModelConfig(c.Structure):
    _fields_ = [
        ("acoustic_model", S),
        ("vocoder", S),
        ("lexicon", S),
        ("tokens", S),
        ("data_dir", S),
        ("noise_scale", F),
        ("length_scale", F),
        ("dict_dir", S),
    ]


class OfflineTtsKokoroModelConfig(c.Structure):
    _fields_ = [
        ("model", S),
        ("voices", S),
        ("tokens", S),
        ("data_dir", S),
        ("length_scale", F),
        ("dict_dir", S),
        ("lexicon", S),
        ("lang", S),
    ]


class OfflineTtsKittenModelConfig(c.Structure):
    _fields_ = [
        ("model", S),
        ("voices", S),
        ("tokens", S),
        ("data_dir", S),
        ("length_scale", F),
    ]


class OfflineTtsZipvoiceModelConfig(c.Structure):
    _fields_ = [
        ("tokens", S),
        ("encoder", S),
        ("decoder", S),
        ("vocoder", S),
        ("data_dir", S),
        ("lexicon", S),
        ("feat_scale", F),
        ("t_shift", F),
        ("target_rms", F),
        ("guidance_scale", F),
    ]


class OfflineTtsPocketModelConfig(c.Structure):
    _fields_ = [
        ("lm_flow", S),
        ("lm_main", S),
        ("encoder", S),
        ("decoder", S),
        ("text_conditioner", S),
        ("vocab_json", S),
        ("token_scores_json", S),
        ("voice_embedding_cache_capacity", I),
    ]


class OfflineTtsSupertonicModelConfig(c.Structure):
    _fields_ = [
        ("duration_predictor", S),
        ("text_encoder", S),
        ("vector_estimator", S),
        ("vocoder", S),
        ("tts_json", S),
        ("unicode_indexer", S),
        ("voice_style", S),
    ]


class OfflineTtsModelConfig(c.Structure):
    _fields_ = [
        ("vits", OfflineTtsVitsModelConfig),
        ("num_threads", I),
        ("debug", I),
        ("provider", S),
        ("matcha", OfflineTtsMatchaModelConfig),
        ("kokoro", OfflineTtsKokoroModelConfig),
        ("kitten", OfflineTtsKittenModelConfig),
        ("zipvoice", OfflineTtsZipvoiceModelConfig),
        ("pocket", OfflineTtsPocketModelConfig),
        ("supertonic", OfflineTtsSupertonicModelConfig),
    ]


class OfflineTtsConfig(c.Structure):
    _fields_ = [
        ("model", OfflineTtsModelConfig),
        ("rule_fsts", S),
        ("max_num_sentences", I),
        ("rule_fars", S),
        ("silence_scale", F),
    ]


class GeneratedAudio(c.Structure):
    _fields_ = [("samples", P), ("n", I), ("sample_rate", I)]


class FeatureConfig(c.Structure):
    _fields_ = [("sample_rate", I), ("feature_dim", I)]


class OfflineTransducerModelConfig(c.Structure):
    _fields_ = [("encoder", S), ("decoder", S), ("joiner", S)]


class OfflineParaformerModelConfig(c.Structure):
    _fields_ = [("model", S)]


class OfflineNemoEncDecCtcModelConfig(c.Structure):
    _fields_ = [("model", S)]


class OfflineWhisperModelConfig(c.Structure):
    _fields_ = [
        ("encoder", S),
        ("decoder", S),
        ("language", S),
        ("task", S),
        ("tail_paddings", I),
        ("enable_token_timestamps", I),
        ("enable_segment_timestamps", I),
    ]


class OfflineTdnnModelConfig(c.Structure):
    _fields_ = [("model", S)]


class OfflineSenseVoiceModelConfig(c.Structure):
    _fields_ = [("model", S), ("language", S), ("use_itn", I)]


class OfflineMoonshineModelConfig(c.Structure):
    _fields_ = [
        ("preprocessor", S),
        ("encoder", S),
        ("uncached_decoder", S),
        ("cached_decoder", S),
        ("merged_decoder", S),
    ]


class OfflineFireRedAsrModelConfig(c.Structure):
    _fields_ = [("encoder", S), ("decoder", S)]


class OfflineDolphinModelConfig(c.Structure):
    _fields_ = [("model", S)]


class OfflineZipformerCtcModelConfig(c.Structure):
    _fields_ = [("model", S)]


class OfflineCanaryModelConfig(c.Structure):
    _fields_ = [
        ("encoder", S),
        ("decoder", S),
        ("src_lang", S),
        ("tgt_lang", S),
        ("use_pnc", I),
    ]


class OfflineWenetCtcModelConfig(c.Structure):
    _fields_ = [("model", S)]


class OfflineOmnilingualAsrCtcModelConfig(c.Structure):
    _fields_ = [("model", S)]


class OfflineMedAsrCtcModelConfig(c.Structure):
    _fields_ = [("model", S)]


class OfflineFunASRNanoModelConfig(c.Structure):
    _fields_ = [
        ("encoder_adaptor", S),
        ("llm", S),
        ("embedding", S),
        ("tokenizer", S),
        ("system_prompt", S),
        ("user_prompt", S),
        ("max_new_tokens", I),
        ("temperature", F),
        ("top_p", F),
        ("seed", I),
        ("language", S),
        ("itn", I),
        ("hotwords", S),
    ]


class OfflineFireRedAsrCtcModelConfig(c.Structure):
    _fields_ = [("model", S)]


class OfflineQwen3ASRModelConfig(c.Structure):
    _fields_ = [
        ("conv_frontend", S),
        ("encoder", S),
        ("decoder", S),
        ("tokenizer", S),
        ("max_total_len", I),
        ("max_new_tokens", I),
        ("temperature", F),
        ("top_p", F),
        ("seed", I),
        ("hotwords", S),
    ]


class OfflineCohereTranscribeModelConfig(c.Structure):
    _fields_ = [
        ("encoder", S),
        ("decoder", S),
        ("language", S),
        ("use_punct", I),
        ("use_itn", I),
    ]


class OfflineModelConfig(c.Structure):
    _fields_ = [
        ("transducer", OfflineTransducerModelConfig),
        ("paraformer", OfflineParaformerModelConfig),
        ("nemo_ctc", OfflineNemoEncDecCtcModelConfig),
        ("whisper", OfflineWhisperModelConfig),
        ("tdnn", OfflineTdnnModelConfig),
        ("tokens", S),
        ("num_threads", I),
        ("debug", I),
        ("provider", S),
        ("model_type", S),
        ("modeling_unit", S),
        ("bpe_vocab", S),
        ("telespeech_ctc", S),
        ("sense_voice", OfflineSenseVoiceModelConfig),
        ("moonshine", OfflineMoonshineModelConfig),
        ("fire_red_asr", OfflineFireRedAsrModelConfig),
        ("dolphin", OfflineDolphinModelConfig),
        ("zipformer_ctc", OfflineZipformerCtcModelConfig),
        ("canary", OfflineCanaryModelConfig),
        ("wenet_ctc", OfflineWenetCtcModelConfig),
        ("omnilingual", OfflineOmnilingualAsrCtcModelConfig),
        ("medasr", OfflineMedAsrCtcModelConfig),
        ("funasr_nano", OfflineFunASRNanoModelConfig),
        ("fire_red_asr_ctc", OfflineFireRedAsrCtcModelConfig),
        ("qwen3_asr", OfflineQwen3ASRModelConfig),
        ("cohere_transcribe", OfflineCohereTranscribeModelConfig),
    ]


class OfflineLMConfig(c.Structure):
    _fields_ = [("model", S), ("scale", F)]


class HomophoneReplacerConfig(c.Structure):
    _fields_ = [("dict_dir", S), ("lexicon", S), ("rule_fsts", S)]


class OfflineRecognizerConfig(c.Structure):
    _fields_ = [
        ("feat_config", FeatureConfig),
        ("model_config", OfflineModelConfig),
        ("lm_config", OfflineLMConfig),
        ("decoding_method", S),
        ("max_active_paths", I),
        ("hotwords_file", S),
        ("hotwords_score", F),
        ("rule_fsts", S),
        ("rule_fars", S),
        ("blank_penalty", F),
        ("hr", HomophoneReplacerConfig),
    ]


class SileroVadModelConfig(c.Structure):
    _fields_ = [
        ("model", S),
        ("threshold", F),
        ("min_silence_duration", F),
        ("min_speech_duration", F),
        ("window_size", I),
        ("max_speech_duration", F),
    ]


class TenVadModelConfig(c.Structure):
    _fields_ = [
        ("model", S),
        ("threshold", F),
        ("min_silence_duration", F),
        ("min_speech_duration", F),
        ("window_size", I),
        ("max_speech_duration", F),
    ]


class VadModelConfig(c.Structure):
    _fields_ = [
        ("silero_vad", SileroVadModelConfig),
        ("sample_rate", I),
        ("num_threads", I),
        ("provider", S),
        ("debug", I),
        ("ten_vad", TenVadModelConfig),
    ]


class SpeechSegment(c.Structure):
    _fields_ = [("start", I), ("samples", P), ("n", I)]
