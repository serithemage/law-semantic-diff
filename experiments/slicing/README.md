# 어떤 조항을 바꾸면 자격 판정이 달라지는가

[분석 결과](results.json) · [법령 발췌 및 출처](sources.json) · [모델 응답](astra.json)

## 법률 사이에 전달되는 변화

공직선거법 제15조 제1항 본문의 선거권 연령을 19세 이상에서 18세 이상으로 바꿨다. 나이는 0~120세 정수, 국민 여부는 0 또는 1이다. 정당법 제22조 제1항은 두 시기의 본문을 각각 고정하고 같은 선거권 변경을 적용했다. 나머지 요건은 충족한다고 가정했다.

| 고정한 정당법 본문 | 참조 경로 | 선거권 변경으로 새로 조건을 충족하는 입력 |
|---|---|---|
| 종전 국회의원 선거권 요건 | party_old → vote | 18세 국민 |
| 개정 후 자체 16세 기준 | party_new에서 vote로 가는 경로 없음 | 없음 |

두 번째 행은 개정 후의 정당법에 과거의 선거권 변경을 다시 적용한 가정 실험이다. 실제 정당법 개정 효과 전체를 측정하지 않는다. 당원 가입의 제한 사유, 동의 절차, 지역구 특례 등은 제외했다. 첫 문장에 공직선거법 조 번호가 나오지 않아도 GPT-6.3-Astra가 선거권 요건을 명세 참조로 연결했다. 대상 조문과 분석할 연령·국적 범위는 미리 선택했다.

### 근거와 판본

[legalize-kr](https://github.com/legalize-kr/legalize-kr)의 공직선거법 [종전](https://github.com/legalize-kr/legalize-kr/blob/d8ba43135e3945504cd8c45728a49f1fc34e94ff/kr/공직선거법/법률.md)·[개정](https://github.com/legalize-kr/legalize-kr/blob/a837d0b723b31d713e0c22866a2c16f28518ee7e/kr/공직선거법/법률.md)과 정당법 [종전](https://github.com/legalize-kr/legalize-kr/blob/f68a7a3d2ce4b5361c11cc3e531ee26b3c3aa3ae/kr/정당법/법률.md)·[개정](https://github.com/legalize-kr/legalize-kr/blob/f52bf22acae74db59e442d8ee77a9f719947da37/kr/정당법/법률.md)에서 첫 문장만 추출했다. 국가법령정보센터의 [공직선거법 제16864호](https://www.law.go.kr/lsRvsDocListP.do?lsId=001725)와 [정당법 제18792호](https://www.law.go.kr/lsRvsDocListP.do?lsId=001722) 개정문으로 변경 문구를 확인했다.

Git 이력은 공포일을 따른다. 예를 들어 [제16671호 기록](https://github.com/legalize-kr/legalize-kr/blob/843eb2101fc1a9a4b4d080c04e647a252c2adba8/kr/공직선거법/법률.md)은 2019년 12월 3일 공포, 2020년 6월 4일 시행으로 표시되며 제15조 본문은 19세다. 그 사이 공포·시행된 제16864호가 연령을 낮췄다. 공포일이나 파일의 시행일 하나만으로 특정 날짜의 전체 법령을 복원할 수 없다. 저장소 이력이 재작성될 수도 있어 발췌와 원본 파일 해시를 보관했다.

## 같은 규칙도 판단 시점에 따라 달라진다

[지방선거 명세](../references/README.md)의 시행일 기준 경과일을 나누어 분석했다. 법률 제18790호 부칙 제1조 단서에 따른 기준일은 2022년 1월 18일이다.

| 입력 범위 | 참조하지만 판정에 영향을 주지 않는 규칙 | 25세 → 18세의 효과 |
|---|---|---|
| 시행 전 | 새 연령 요건 | 없음 |
| 시행일부터 | 종전 연령 요건 | 다른 요건을 충족한 18~24세가 새로 포함 |
| 전체 | 없음 | 시행일부터만 발생 |

제28조의 행정구역 변경 효과는 주민등록 기간 입력에 이미 반영됐다고 가정한다. 별도 수식이 없는 조항은 이 분석에서 영향 여부를 판정할 수 없다.

## 방법과 재현

1. 대상 판정에서 이름이 있는 규칙까지 가장 짧은 참조 경로를 하나씩 찾는다. 경로가 없으면 unreachable이다.
2. 같은 입력에서 특정 규칙을 사용하는 모든 위치를 함께 거짓 또는 참으로 고정한다. Z3가 결과가 달라지는 입력을 찾으면 influential, 없으면 masked로 분류한다. positive와 negative는 각각 거짓에서 참으로 고정할 때 자격을 얻거나 잃는 사례다. 가상의 규칙 개입이므로 그 자체가 실제 개정 반례는 아니다.
3. 실제 변경식으로 바꿔 다시 검사한다. amendment의 gained와 lost가 구체적인 반례다. 복수 변경은 함께 적용한다. 판정에 영향을 줄 수 있는 규칙도 특정 변경에서는 차이가 없을 수 있다.

저장소 루트에서 아래 명령을 실행한다. 기본 분석과 테스트는 저장된 명세를 사용한다.

```sh
uv run --locked python -m experiments.slicing.check
uv run --locked python -m unittest tests.test_semantic_slice
uv run --locked python -m experiments.slicing.sources > refreshed.json
diff -u experiments/slicing/sources.json refreshed.json
```

마지막 두 명령은 원본 파일을 다시 내려받아 비교한다. 모델을 재호출하려면 다음 명령을 사용한다. 첫 명령은 발췌문과 출처를 Codex CLI로 GPT-6.3-Astra에 전달한다.

```sh
uv run --locked python -c "from lawdiff.generation import generate; from pathlib import Path; generate(Path('experiments/slicing/sources.json'), Path('trial.json'), Path('experiments/slicing/prompt.txt'))"
jq -r .raw trial.json > model.json
uv run --locked python -m experiments.slicing.check model.json
```

사용자 명세도 model.json처럼 domain, rules, targets를 작성하면 된다. targets는 이름과 판정식의 사전이다. changes는 교체할 기존 규칙 이름과 변경식의 사전이며 생략할 수 있다.
