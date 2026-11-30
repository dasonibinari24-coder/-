# 화성 AI 통화·회의비서 — 심사용 서비스 URI 및 소스 안내

## 실제 서비스 URI

https://simple-remark-drum-atmosphere.trycloudflare.com

이 주소는 심사 기간 동안 노트북에서 실행 중인 로컬 AI 분석 서버에 연결됩니다.
음성 파일을 업로드하면 faster-whisper 기반 전사, 화자 분리, 특이발언 분석, 요약 및 보고서 생성을 실제로 수행합니다.

> 심사 기간 동안 노트북과 인터넷 연결을 유지해야 합니다. 서비스가 응답하지 않으면 실행 중인 로컬 서버 또는 임시 터널이 중단된 상태입니다.

## 소스코드 저장소

https://github.com/dasonibinari24-coder/-

## 로컬 실행

1. 압축을 푼 뒤 `HwaseongAICallMeetingAssistant.exe`를 실행하거나 Python 환경에서 `python app.py`를 실행합니다.
2. 브라우저에서 `http://127.0.0.1:8080`으로 접속합니다.
3. MP3, WAV, M4A, MP4 파일을 업로드합니다.

## 기능

- faster-whisper 기반 한국어 음성 전사
- 화자 분리 및 화자별 통화 전문
- 욕설·모욕·위협·반복 민원 등 검토 발언 탐지
- AI 요약, 요청·결정사항, 키워드·통계 시각화
- HWPX, HWP, DOCX 보고서 생성

## 보안 및 유의사항

- 제출용 소스에는 `.env`, Hugging Face 토큰, 실제 음성 파일이 포함되지 않습니다.
- AI 분석 결과는 참고용이며, 민원 대응 전 원음 녹취 확인이 필요합니다.
