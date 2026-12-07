from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

# 라이브러리 로딩
from transformers import pipeline, AutoTokenizer, AutoModelForCausalLM, AutoModelForAudioClassification, AutoFeatureExtractor
import torch
import librosa
import numpy as np

# Whisper 음성 인식
def transcribe_audio(audio_path):
    whisper_pipe = pipeline("automatic-speech-recognition", model="openai/whisper-small", framework="pt")
    result = whisper_pipe(audio_path)
    return result["text"]

# 감정 분류용 모델 로딩
emotion_model_id = "firdhokk/speech-emotion-recognition-with-openai-whisper-large-v3"  # 공개된 모델일 경우
emotion_model = AutoModelForAudioClassification.from_pretrained(emotion_model_id)
feature_extractor = AutoFeatureExtractor.from_pretrained(emotion_model_id, do_normalize=True)
id2label = emotion_model.config.id2label

# KoAlpaca 모델 로딩
koalpaca_id = "beomi/KoAlpaca-Polyglot-5.8B"
tokenizer = AutoTokenizer.from_pretrained(koalpaca_id)
koalpaca_model = AutoModelForCausalLM.from_pretrained(
    koalpaca_id,
    device_map="auto",
    torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32
)

# 감정 예측 함수
def preprocess_audio(audio_path, feature_extractor, max_duration=30.0):
    audio_array, sampling_rate = librosa.load(audio_path, sr=feature_extractor.sampling_rate)
    max_length = int(feature_extractor.sampling_rate * max_duration)
    if len(audio_array) > max_length:
        audio_array = audio_array[:max_length]
    else:
        audio_array = np.pad(audio_array, (0, max_length - len(audio_array)))
    inputs = feature_extractor(audio_array, sampling_rate=feature_extractor.sampling_rate, return_tensors="pt", truncation=True)
    return inputs

def predict_emotion(audio_path, model, feature_extractor, id2label):
    inputs = preprocess_audio(audio_path, feature_extractor)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = model.to(device)
    inputs = {key: value.to(device) for key, value in inputs.items()}
    with torch.no_grad():
        outputs = model(**inputs)
    predicted_id = torch.argmax(outputs.logits, dim=1).item()
    return id2label[predicted_id]

# KoAlpaca 추천 함수
def recommend_menu_smart(user_text, emotion):
    prompt = f"""
### 상황 설명:
고객이 이렇게 말했어요: "{user_text}"
말투를 분석해보니 감정 상태는 대체로 "{emotion}"로 보입니다.

### 카페 직원의 대답:
고객님의 요청과 분위기에 어울리는 음료를 하나 추천하고, 간단한 이유도 알려주세요.
"""
    inputs = tokenizer(prompt, return_tensors="pt").to(koalpaca_model.device)
    outputs = koalpaca_model.generate(
        **inputs,
        max_new_tokens=100,
        do_sample=True,
        top_k=50,
        temperature=0.8
    )
    response = tokenizer.decode(outputs[0], skip_special_tokens=True)
    return response.split("### 카페 직원의 추천:")[-1].strip()

# FastAPI 서버 설정
app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/process")
async def process_audio(audio: UploadFile = File(...)):
    audio_path = "temp.wav"
    with open(audio_path, "wb") as f:
        f.write(await audio.read())

    text = transcribe_audio(audio_path)
    emotion = predict_emotion(audio_path, emotion_model, feature_extractor, id2label)
    recommendation = recommend_menu_smart(text, emotion)

    return {"text": text, "emotion": emotion, "recommendation": recommendation}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)