# Storyboard Video

그림과 JSON 타임라인을 24fps 또는 30fps MP4로 렌더링하는 Python 프로그램입니다. 컷마다 초점을 향해 천천히 확대하고, 선택한 영역에 동작을 넣을 수 있습니다. 낭독 음원, 자막, 건반 선율을 조합하고 마지막 그림 위에 원작과 영상 제작 크레딧을 한 장씩 표시합니다.

## Codex로 영상 만들기

Codex 채팅에서 만들고 싶은 영상을 설명하면, Codex가 장면 설정과 자막 파일을 작성하고 이 프로그램을 실행해 PC에 MP4를 저장합니다.

1. GitHub에서 **Code → Download ZIP**을 선택하고 압축을 풉니다. PC에 Python 3.11을 설치합니다.
2. ChatGPT 데스크톱 앱에서 압축을 푼 폴더(`render.py`가 있는 곳)를 열고 Codex 채팅을 시작합니다. [데스크톱 앱 시작 안내](https://learn.chatgpt.com/docs/quickstart)
3. 그 안에 `my-video` 폴더를 만들고, 사용할 그림과 대본을 넣습니다. 그림을 보여줄 순서에 맞춰 `01.jpg`, `02.jpg`처럼 이름을 붙입니다.
4. 아래 요청에서 제목과 이름을 바꿔 Codex에 보냅니다.

> `my-video`에 넣은 그림과 대본으로 본편 10초짜리 영상을 만들어줘. 그림은 파일 이름 순서대로 쓰고, 첫 2초에는 제목 ‘나의 이야기’를 보여줘. 그 다음부터 맑은 고딕으로 한글 자막을 넣어줘. 잔잔한 건반 음악을 깔고, 본편 뒤에 2초 동안 영상 제작 크레딧에 [이름]을 넣어줘. 필요한 Python 패키지를 설치하고 `render.py`로 실행해서 720p, 24fps의 `my-video/preview.mp4`를 만들어줘.

결과를 본 뒤에는 같은 채팅에서 “두 번째 장면을 1초 더 보여주고 `preview-v2.mp4`로 저장해줘”처럼 수정할 수 있습니다. 녹음한 내레이션이 있으면 같은 폴더에 넣고 파일 이름을 알려주세요. 대본을 음성으로 만들려면 [음성 합성 안내](#선택-기능으로-음성-합성하기)를 참고하세요.

## 처음 실행하기

Python 3.11 환경에서 다음 명령을 실행합니다. Windows에서는 가상환경을 만든 뒤 `.venv\Scripts\Activate.ps1`로 활성화할 수 있습니다.

```sh
python -m venv .venv
# Activate the virtual environment before continuing.
python -m pip install -r requirements.txt
python -m unittest -v
```

테스트는 임시 폴더에 단색 이미지 두 장을 만들고, 제목·모션·자막·음악·크레딧을 포함한 7초짜리 영상의 프레임과 소리를 확인합니다. 외부 이미지나 AI 모델 없이 실행할 수 있습니다.

직접 사용할 그림 두 장을 `first.jpg`, `second.jpg`로 저장하고 `example.json`과 같은 폴더에 둡니다. 예시의 제목과 크레딧을 바꾼 뒤 실행합니다.

```sh
python render.py example.json preview.mp4 --music
```

10초 본편과 크레딧 두 장을 합쳐 총 20초입니다. 출력 파일이 이미 있으면 다른 이름을 지정하세요.

## 타임라인과 음향

- `duration_seconds`는 본편 길이입니다. `scenes`의 첫 컷은 0초에 시작하고 각 컷의 끝은 다음 컷의 시작과 같아야 합니다. `scene_id`는 컷마다 고유합니다.
- `image`는 JSON이 있는 폴더 안의 상대 경로입니다. 그림은 출력 비율에 맞춰 중앙을 기준으로 잘립니다. 가로와 세로 픽셀 수는 짝수로 지정합니다.
- `zoom`은 1 이상인 최종 확대 배율입니다. `focus`의 가로·세로 값은 왼쪽 위 0에서 오른쪽 아래 1 사이입니다. `hold`는 줌이 끝난 뒤 머무는 초입니다.
- `title_seconds` 뒤에 첫 자막이 시작되도록 UTF-8 SRT를 준비합니다. 자막에는 일반 텍스트만 사용합니다. 한글은 JSON 최상위에 `"font": "Malgun Gothic"`처럼 설치된 한글 글꼴을 지정합니다.
- `credits`의 각 항목에는 역할, 이름, 최대 다섯 줄의 설명과 표시 시간을 넣습니다. 본편 뒤에 각 카드의 시간이 더해집니다. 문장이 길면 미리보기에서 줄바꿈을 확인하세요.
- `--audio`는 0초부터 재생할 내레이션 파일입니다. 도입부의 침묵을 포함해 본편 길이 안에 맞춥니다. `--music`은 코드로 합성한 건반 선율을 추가합니다. 전체 길이가 42초 이상이면 마지막 30초에 선율이 다시 나옵니다.

```sh
python render.py example.json film.mp4 --audio voice.wav --srt captions.srt --fps 30 --music
```

## 부분 동작

다음 내용을 `motion.json`으로 저장한 뒤 `python render.py example.json motion.mp4 --motion motion.json`을 실행합니다. 예제의 `second.jpg` 자리에는 첫 그림과 구도가 같은 다음 자세 이미지를 사용하면 자연스럽습니다.

```json
{
  "actions": [{
    "scene_id": "01",
    "box": [0.2, 0.3, 0.7, 0.9],
    "keys": [{"at": 0.6, "image": null}, {"at": 1.8, "image": "second.jpg"}]
  }]
}
```

`box`는 왼쪽, 위, 오른쪽, 아래를 0~1 사이로 나타냅니다. `at`은 각 컷 시작부터의 초입니다. 첫 키는 기본 그림을 쓰고, 이후 키는 모션 JSON 기준의 이미지 경로를 씁니다. OpenCV로 두 자세를 혼합하고 영역 가장자리를 부드럽게 연결합니다. 외부 RIFE 구현과 가중치는 포함하지 않습니다.

## 선택 기능으로 음성 합성하기

로컬에 Supertonic 3 모델을 준비하고 `python -m pip install supertonic==1.3.1`로 음성 합성 패키지를 설치한 환경에서 사용합니다. 모델 자동 다운로드는 꺼져 있습니다. 합성할 대본은 시간대가 겹치지 않는 SRT로 작성합니다. 한국어 대본에는 `--lang ko`를 사용합니다.

```sh
python narrate.py narration.srt voice.wav --lang en
```

기본 음색은 M2입니다. 문장이 너무 길면 해당 자막의 시간을 늘리거나 대사를 줄입니다. 다른 언어의 자막을 표시하려면 같은 시간대의 별도 자막을 `render.py --srt`에 지정합니다.

## 배포 범위

이 저장소에는 렌더링 코드, 설정 예제, 테스트만 담았습니다. 작품 원문, 그림, 음원, 완성 영상, 글꼴, 모델 파일은 제공하지 않습니다. 각자 사용 권한이 있는 자료로 작업하세요. FFmpeg는 imageio-ffmpeg를 통해 실행하며 H.264 인코더와 libass가 필요합니다. 입력 자료와 결과물은 로컬에서 처리합니다.
