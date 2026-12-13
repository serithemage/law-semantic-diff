# Law Semantic Diff

[실험 결과 보기](https://serithemage.github.io/law-semantic-diff/) · [법령 연결 지도](https://serithemage.github.io/law-semantic-diff/map.html) · [후보 33건의 판정 근거](impact/report.md) · [데이터 다운로드](https://github.com/serithemage/law-semantic-diff/releases/tag/data-2026-12-13)

법령을 개정하면 어떤 조건에서 누구의 판정이 바뀔까? 이 연구용 프로토타입은 대한민국 법령의 참조 경로를 찾아 **같은 입력에서 개정 전후의 결과가 달라지는 사례**를 제시한다.

## 대표 실험

공직선거법 제15조 제1항 본문의 선거권 연령만 18세에서 17세로 낮춘다고 가정했다. 본문을 인용하는 국민투표법 제9조에 다른 요건을 충족한 17세 국민을 대입하면 연령 요건의 판정이 바뀐다.

| 후보 33건의 분류 | 건수 | 의미 |
|---|---:|---|
| 판정 변화 | 6 | Z3가 생성된 명세에서 반례를 찾았다. 이 중 2건은 중간 조문 해석이 필요하다. |
| 검토 필요 | 2 | 문맥에 따라 판정이 다르거나 해석이 필요하다. |
| 관련 근거 부족 | 25 | 모델이 해당 경로에서 관련성을 확인하지 못했다. |
| 명세상 동등 | 0 | 전후 판정이 같다고 증명된 후보는 없었다. |

실제 발의·시행을 전제하지 않은 가상 실험이다. 독립적인 법률 전문가 평가를 거치지 않았으므로 6/33은 정확도나 재현율이 아니다. 법률 자문이나 자격 판정에 사용하지 말고 [공식 원문](https://www.law.go.kr/)을 확인한다.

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
- [실험과 명세 가이드](EXPERIMENTS.md)에서 자체 DSL, Catala, 독립 모델 비교와 오류 사례를 살펴볼 수 있다.
- [웹 보고서 원고](publication/README.md)와 [기계 판독 결과](impact/results.json)를 제공한다.

## 기여와 이용 조건

[기여 안내](CONTRIBUTING.md) · [보안 신고](SECURITY.md) · [출처와 이용 조건](NOTICE.md)

프로젝트 코드는 [Apache-2.0](LICENSE)을 적용한다. 법령 원문과 제3자 자료에는 각 출처의 이용 조건이 적용된다. 새로 추론할 때는 입력 문서가 모델 서비스에 전송될 수 있다.
