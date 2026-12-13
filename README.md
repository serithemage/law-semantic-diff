# Law Semantic Diff

[실험 결과 보기](https://serithemage.github.io/law-semantic-diff/) · [법령 연결 지도](https://serithemage.github.io/law-semantic-diff/map.html) · [후보 33건의 판정 근거](impact/report.md) · [데이터 다운로드](https://github.com/serithemage/law-semantic-diff/releases/tag/data-2026-12-13)

법령을 개정하면 어떤 조건에서 누구의 판정이 바뀔까? 이 연구용 프로토타입은 대한민국 법령의 참조 경로를 찾아 **같은 입력에서 개정 전후의 결과가 달라지는 사례**를 제시한다.

## 누구에게 유용할까?

법령 개정으로 **누가 새로 혜택을 받고, 누가 기존 자격을 잃는지** 검토하거나 함께 확인할 조문을 찾는 사람에게 유용하다. 지금은 연구자가 실험을 재현하고 입법·정책 전문가가 검토할 사례를 선별하는 데 적합하다.

| 사용자 | 검토할 질문 |
|---|---|
| 국회의원·보좌진 | 한 조문의 연령 기준을 바꾸면 어느 법률의 자격 요건까지 달라질까? |
| 국회입법조사처·국회 법제실 | 개정 취지와 달리 기존 권리를 잃는 사례나 예외가 빠진 조문은 없을까? |
| 법제처·법제 담당자 | 상위법 개정 시 어떤 시행령과 시행규칙을 함께 살펴봐야 할까? |
| 중앙부처·지자체 정책 담당자 | 지원금 기준과 경과조치를 바꾸면 기존 수급자의 자격은 언제 달라질까? |
| 변호사·법무법인 | 핵심 조항을 직접 인용하거나 다른 조문을 거쳐 준용하는 규정은 무엇일까? |
| 기업 법무·컴플라이언스 조직 | 규제 변경에 따라 어떤 근거 조문과 내부 규정을 대조해야 할까? |
| 법학·AI·형식검증 연구자와 개발자 | 모델이 ‘이상’을 ‘초과’로 잘못 옮겼을 때 어떤 입력이 오류를 드러낼까? |
| 시민단체·언론 | 개정안의 영향을 받는 집단을 설명할 구체적인 사례와 근거는 무엇일까? |

[법령 연결 지도](https://serithemage.github.io/law-semantic-diff/map.html)에서 참조 관계를 따라가거나 [가상 지원금 예제](experiments/README.md#가상-지원금-개정안)로 자격 변화를 확인할 수 있다. 조세·복지·노동·금융·개인정보보호 분야의 적용 가능성은 추가 검증이 필요하다. 실제 영향 인구를 추산하거나 기업 내부 규정을 자동으로 대조하지는 않는다.

## 대표 실험

공직선거법 제15조 제1항 본문의 선거권 연령만 18세에서 17세로 낮춘다고 가정했다. 본문을 인용하는 국민투표법 제9조에 다른 요건을 충족한 17세 국민을 대입하면 연령 요건의 판정이 바뀐다.

| 후보 33건의 분류 | 건수 | 의미 |
|---|---:|---|
| 판정 변화 | 6 | Z3가 생성된 명세에서 반례를 찾았다. 이 중 2건은 중간 조문 해석이 필요하다. |
| 검토 필요 | 2 | 문맥에 따라 판정이 다르거나 해석이 필요하다. |
| 관련 근거 부족 | 25 | 모델이 해당 경로에서 관련성을 확인하지 못했다. |
| 명세상 동등 | 0 | 전후 판정이 같다고 증명된 후보는 없었다. |

실제 발의·시행을 전제하지 않은 가상 실험이다. 독립적인 법률 전문가 평가를 거치지 않았으므로 6/33은 정확도나 재현율이 아니다. 법률 자문이나 자격 판정에 사용하지 말고 [공식 원문](https://www.law.go.kr/)을 확인한다.

## 프로젝트 구조

| 경로 | 역할 |
|---|---|
| [lawdiff/](lawdiff/) | 명세 해석, Z3 판정 비교, 의미 의존성 분석과 공통 입출력 |
| [national/](national/) | 전국 법령 수집, 데이터베이스 복원, 그래프 탐색과 개정 영향 분석 |
| [examples/](examples/) | 최소 실행 예제와 공직선거법 기준 명세 |
| [experiments/](experiments/README.md) | 실험별 코드, 입력, 프롬프트, 모델 응답과 결과 |
| [impact/](impact/) | 대표 가상 개정안과 후보 33건의 분석 기록 |
| [tests/](tests/) | 엔진, 실험, 그래프 및 배포 테스트 |
| [publication/](publication/) | GitHub Pages 보고서, 공유 이미지와 빌드 도구 |
| [.github/workflows/](.github/workflows/) | 데이터 복원, 실험 재현, 검증 및 Pages 배포 |

`national-data/`, `national.sqlite`, `national.html`, `_site/`는 로컬에서 생성하며 Git에서 제외한다.
저장소 루트에서 `uv run --locked python -m lawdiff` 또는 기존 `uv run --locked lawdiff.py`를 사용한다.

## 재현하기

Python 3.12 이상과 [uv](https://docs.astral.sh/uv/)를 사용한다. 저장된 모델 응답을 재생하므로 API 키가 필요 없다.

```sh
git clone --depth 1 https://github.com/serithemage/law-semantic-diff.git
cd law-semantic-diff
uv run --locked lawdiff.py examples/benefit.json
bash verify.sh
```

전국 그래프를 복원하려면 압축 파일 약 55 MiB와 데이터베이스 약 344 MiB를 위한 공간이 필요하다. 이미 복원한 경우 첫 줄은 건너뛴다.

```sh
uv run --locked python -m national.portable national.sqlite --download
uv run --locked python -m national.check national.sqlite
uv run --locked python -m national.impact impact/proposal.json --depth 2 --records impact/records --markdown
```

## 연구 자료

- [가상 개정안 입력과 영향 분석](impact/README.md)에서 판본 고정, 역방향 탐색, GPT-6.3-Astra 명세 생성, Z3 검증 과정을 설명한다.
- [전국 법령 그래프](national/README.md)는 2026년 12월 13일의 현행 중앙 법령 5,643건을 대상으로 한다. 연결 535,738건은 검토 후보다. 전체를 형식검증하지 않았다.
- [실험과 명세 가이드](experiments/README.md)에서 자체 DSL, Catala, 독립 모델 비교와 오류 사례를 살펴볼 수 있다.
- [웹 보고서 원고](publication/README.md)와 [기계 판독 결과](impact/results.json)를 제공한다.

## 기여와 이용 조건

[기여 안내](CONTRIBUTING.md) · [보안 신고](SECURITY.md) · [출처와 이용 조건](NOTICE.md)

프로젝트 코드는 [Apache-2.0](LICENSE)을 적용한다. 법령 원문과 제3자 자료에는 각 출처의 이용 조건이 적용된다. 새로 추론할 때는 입력 문서가 모델 서비스에 전송될 수 있다.
