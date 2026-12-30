# 수팰리스 공동자금 관리

공동자금의 입출금 원장과 관리비 정산 현황을 공개 Pages 사이트로 보여주는 정적 웹사이트입니다. 저장소와 Pages는 공개 상태이며, 여기에 커밋한 거래 내역은 누구나 볼 수 있습니다.

## 구조

- `index.html`: 현황과 입출금 원장
- `data/ledger.json`: 정규화된 거래 기록 및 납부월 확인 상태
- `.github/workflows/pages.yml`: main 변경 시 GitHub Pages 배포

## 비정기 입출금 내역 반영

1. 통장 내역의 거래일, 입금/출금, 금액, 적요를 확인합니다.
2. 입금이면 호수와 관리비 대상 월을 별도 확인합니다. 대상 월이 불분명하면 `feeMonth`를 비워 두고 `review`로 남깁니다.
3. 출금은 실제 거래 적요와 금액을 기록합니다.
4. `data/ledger.json`에 중복 없는 거래를 추가합니다. 잔액은 기초 잔액에 거래 금액을 합산해 표시합니다.
5. 변경을 커밋하면 Actions가 Pages를 갱신합니다.

미확인 입금은 미납으로 단정하지 않습니다. 확인 필요 상태는 관리자가 대상 월과 근거를 확인한 뒤 정리합니다. 이전에 공개된 자료의 원본은 [기존 관리 사이트](https://supalace-management.yonginkim.chatgpt.site/)에서 확인할 수 있습니다.

## 거래 데이터 필드

각 항목은 `id`, `date`(YYYY-MM-DD), `direction`(`in` 또는 `out`), `amount`(원 단위 정수), `memo`, `unit`, `feeMonth`, `status`, `note`를 사용합니다. 거래 내역을 정산월로 임의 이동하지 말고 실제 입금일과 관리비 대상월을 각각 보존합니다.

## Pages

저장소 Settings → Pages에서 Source를 **GitHub Actions**로 설정합니다. 첫 배포가 완료되면 Pages URL이 Actions 배포 결과에 표시됩니다.
