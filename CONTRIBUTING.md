# 기여 안내

[이슈 작성 화면](https://github.com/serithemage/law-semantic-diff/issues/new/choose)에서 법령 검토, 실행 오류, 기능·연구 제안, 사용 질문 중 하나를 선택하세요. 이슈는 공개되므로 가상 사례와 공개된 문서만 사용해 주세요. [보안 취약점은 비공개로 신고](https://github.com/serithemage/law-semantic-diff/security/advisories/new)해 주세요.

## 코드와 테스트 기여

1. 법령명, 조문 번호, 시행일, 공식 원문 링크를 기록합니다. 가상 변경은 실제 개정과 구분합니다.
2. 기대 판정과 실제 판정이 갈리는 최소 사례를 만듭니다. 명세가 틀린 경우와 검증기가 틀린 경우를 구분합니다.
3. Python 3.12 이상과 uv를 준비하고 저장소 루트에서 `bash verify.sh`를 실행합니다. 전국 그래프는 [복원 안내](national/README.md)에 따라 별도로 검사합니다.
4. 변경 이유와 재현 명령을 PR에 적어 주세요. 비밀정보와 개인 식별 자료는 [보안 안내](SECURITY.md)를 따릅니다.

코드 기여는 Apache-2.0 조건으로 받습니다. 데이터에는 원출처와 이용 조건을 명시해 주세요.
