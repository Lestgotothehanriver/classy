# Classy AWS 배포

운영 API: https://api.classystudy.com

AWS 환경은 새 데이터베이스와 빈 미디어 저장소로 시작했습니다. 기존 Render의 사용자, 구매, 채팅 메시지, 업로드 파일은 가져오지 않았습니다. 이 문서의 인프라 상태와 검증 결과는 기존 배포 기록이며 현재 운영 상태는 별도로 확인해야 합니다.

## 리소스

- 리전: `ap-northeast-2` (서울)
- EC2: `i-0be45a8fcec97bfa0`, `t3.medium`, 2 vCPU / 4 GiB RAM
- Elastic IP: `15.165.25.7`, 기존 DNS와 TLS 인증서 유지
- 루트 디스크: 30 GiB gp3
- RDS: `classy-test-db`, PostgreSQL 18.3, `db.t4g.micro`, 비공개 및 암호화
- 애플리케이션 DB: `classy_production`, 전용 애플리케이션 계정
- RDS 저장소: 20 GiB, 자동 확장 최대 100 GiB, 삭제 방지 활성화
- S3: `classy-prod-media-482178843291-apne2`, 비공개, 암호화, TLS 전용
- Redis: 로컬 전용, 최대 256 MiB, 채널과 캐시에 사용
- 계정 예산: `Classy monthly 300 USD`, 월 300 USD 대시보드 추적

EC2는 무제한 CPU 크레딧 비용을 피하기 위해 표준 크레딧을 사용합니다. 예산은 지출을 추적할 뿐 요금을 중단하지 않으며 이메일 수신자는 설정되지 않았습니다. RDS 자동 백업 보관 기간은 기존 1일을 유지했고, 이전 데이터 마이그레이션을 위한 별도 백업이나 스냅샷은 만들지 않았습니다.

## 실행 환경

코드 경로는 `/home/ubuntu/classy-aws`, 환경 파일은 `/home/ubuntu/classy-aws/.env`입니다. 환경 파일 권한은 0600으로 유지하고 커밋하거나 출력하지 마세요. Django 설정은 `DJANGO_SETTINGS_MODULE=config.settings.aws`를 사용합니다.

S3는 저장된 AWS 접근 키 대신 EC2 인스턴스 역할을 사용하고, RDS 연결은 AWS CA 인증서를 검증합니다. `classy.service`에서 Uvicorn 워커 두 개가 실행되며, Nginx가 HTTPS 종료와 WebSocket 프록시를 담당합니다. 접근 로그에는 쿼리 문자열을 기록하지 않습니다.

기존 로컬 SSH 설정의 `ssh classy-aws`로 접속한 뒤 다음 명령으로 확인합니다.

```sh
systemctl is-active classy nginx redis-server
curl -fsS https://api.classystudy.com/healthz/
cd /home/ubuntu/classy-aws
export DJANGO_SETTINGS_MODULE=config.settings.aws
/home/ubuntu/classy_aws_venv/bin/python manage.py check --deploy --fail-level WARNING
/home/ubuntu/classy_aws_venv/bin/python manage.py migrate --check
```

초기 관리자 사용자 이름은 `superuser_classy`이며 이메일과 비밀번호는 기존 Render 초기 설정에서 가져왔습니다. 관리자 API는 이메일로, Django `/admin/`은 사용자 이름으로 로그인합니다. 기존 모의 배포 테스트 이후 초기 관리자와 과목·지역 기준 데이터만 남았습니다.

## 업데이트 배포

저장소 루트의 Git Bash에서 실행합니다. 각 명령은 해당 구성 요소만 배포합니다. `all`은 웹과 API만 배포하며 Nginx는 포함하지 않습니다.

```sh
bash deploy/aws/deploy.sh api    # Django 소스, 마이그레이션, 서비스 재시작
bash deploy/aws/deploy.sh web    # 웹 빌드 및 릴리스 전환
bash deploy/aws/deploy.sh nginx  # 웹 Nginx 설정 비교 및 적용
```

여러 구성 요소를 변경했다면 API, 웹, 변경된 경우 Nginx 순서로 배포합니다. Nginx 명령은 `/etc/nginx/snippets/classy-web-locations.conf`와 차이를 보여주고 대화형 확인을 받은 뒤 백업합니다. 이후 `nginx -t`가 성공하면 reload하며, 검사 또는 reload 실패 시 기존 파일을 복원합니다. 검토 후 서버 설정이 변경되었다면 적용을 중단합니다. 동일한 설정이면 reload하지 않습니다.

이 명령은 웹 스니펫 전체를 교체하므로 서버에만 존재하는 변경 사항도 diff에서 확인하세요. API Nginx 설정이나 웹사이트의 server 블록은 교체하지 않습니다. 대상 서버에서 sudo 권한이 필요합니다.

소스를 `/home/ubuntu/classy-aws`에 수동 전송할 때는 `.env`, `.git`, 가상환경, 로컬 DB, 비밀정보, 미디어 및 정적 빌드 결과를 제외하세요. `prepare-host.sh`는 호스트 최초 구성용이므로 일반 업데이트마다 실행하지 않습니다.

서버에서 직접 API를 갱신할 경우:

```sh
cd /home/ubuntu/classy-aws
export DJANGO_SETTINGS_MODULE=config.settings.aws
/home/ubuntu/classy_aws_venv/bin/pip install -r requirements.txt
/home/ubuntu/classy_aws_venv/bin/python manage.py check --deploy --fail-level WARNING
/home/ubuntu/classy_aws_venv/bin/python manage.py migrate --noinput
/home/ubuntu/classy_aws_venv/bin/python manage.py seed_reference_data
/home/ubuntu/classy_aws_venv/bin/python manage.py collectstatic --noinput
sudo systemctl restart classy
curl -fsS https://api.classystudy.com/healthz/
```

## S3 강의 직접 업로드 사전 설정

`/lectures/uploads/`를 사용하는 클라이언트를 배포하기 전에 검토된 S3 설정을 한 번 적용합니다. 공개 웹 출처에서만 브라우저 POST를 허용하고, 완료되지 않은 임시 객체는 하루 뒤 삭제합니다.

```sh
aws s3api put-bucket-cors \
  --bucket classy-prod-media-482178843291-apne2 \
  --cors-configuration file://deploy/aws/s3-direct-upload-cors.json
aws s3api put-bucket-lifecycle-configuration \
  --bucket classy-prod-media-482178843291-apne2 \
  --lifecycle-configuration file://deploy/aws/s3-direct-upload-lifecycle.json
```

`s3-direct-upload-ec2-role-policy.json`을 EC2 인스턴스 역할에 연결합니다. S3 `HeadObject`에는 `s3:GetObject`, `CopyObject`에는 원본의 `s3:GetObject`와 대상의 `s3:PutObject` 권한이 필요합니다. `s3:HeadObject`와 `s3:CopyObject`는 유효한 IAM 액션 이름이 아닙니다. 직접 업로드 POST 정책은 `x-amz-server-side-encryption=AES256`을 요구합니다. 버킷은 비공개로 유지하며 API 내부 코덱 검사에만 짧은 유효기간의 GET URL을 사용합니다.

## 예약 마케팅 캠페인

검토된 `classy-marketing-campaigns.service`와 `classy-marketing-campaigns.timer`를 `/etc/systemd/system/`에 설치하고 타이머를 활성화합니다. 타이머는 API 서비스와 같은 Django 설정 및 환경을 사용해 매분 `send_due_marketing_campaigns`를 실행합니다.

```sh
sudo cp deploy/aws/classy-marketing-campaigns.service /etc/systemd/system/
sudo cp deploy/aws/classy-marketing-campaigns.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now classy-marketing-campaigns.timer
systemctl list-timers classy-marketing-campaigns.timer
```

API의 `nginx.conf`는 `/etc/nginx/sites-enabled/classy`를 통해 `/etc/nginx/sites-available/classy-aws`에 연결됩니다. reload 전 `sudo nginx -t`를 실행하세요. 이전 코드 디렉터리만 복원해도 DB 마이그레이션은 롤백되지 않으며, 예전의 비어 있거나 잘못된 DB 설정으로 복구하는 것은 권장하지 않습니다.

## 클라이언트 및 스토어 설정

- Flutter 빌드는 `--dart-define=API_BASE_URL=https://api.classystudy.com`을 사용하고 데모 백엔드·인증 플래그를 꺼야 합니다. 기존 백엔드 배포에서 Flutter 소스나 설치된 앱은 변경하지 않았습니다.
- 기존 Render 관리자·사이트 배포는 대상을 변경하거나 재배포하지 않았습니다.
- Apple App Store Server Notifications V2 주소는 `https://api.classystudy.com/cash/webhook/apple/`입니다.
- AWS 운영 서비스는 `APPLE_IAP_ENVIRONMENT=PRODUCTION`을 사용합니다. 일반 계정은 운영 거래만 허용합니다. 서버에서 `User.iap_environment='SANDBOX'`인 전용 Apple 심사 계정을 만들 수 있으며 사용자가 직접 변경할 수 없습니다. 이 계정은 검증된 Apple 샌드박스 구매만 허용하고 실제 매출을 기록하지 않으며 Google 구매를 할 수 없습니다. 해당 대여의 샌드박스 플래그는 불변이며 강사 수익·정산 신청·월간 수익 순위에서 제외됩니다. 기존 구매나 잔액이 있는 계정의 환경은 변경하지 마세요.
- Apple 알림은 두 환경을 검증하고 서명된 거래 환경과 저장된 구매 환경이 일치할 때 환불을 반영합니다. 서명이 유효하지 않으면 다른 환경으로 재시도하지 않습니다. 운영과 샌드박스 알림 URL은 모두 AWS 주소를 사용합니다.
- Google Pub/Sub 인증 푸시의 엔드포인트와 audience는 모두 `https://api.classystudy.com/cash/webhook/google/`이어야 합니다. AWS 백엔드의 audience 설정은 준비됐지만 외부 구독은 변경하지 않았습니다.
- Google 서비스 계정 토큰 인증과 Firebase 자격증명 로딩은 기존 배포에서 통과했습니다. 실제 SMS, 기기 푸시, 스토어 구매는 사용자·기기 검증이 필요하며 당시 실행하지 않았습니다.

## 검증

이전 배포 검증은 S3 직접 업로드 도입 전 결과입니다. 해당 변경을 배포하기 전 H.264/AAC MP4의 강의 생성과 재생, HEVC/VP9 및 손상 MP4의 `video` 필드 오류, 세 건의 동시 완료 요청 중 최대 두 건 진행 및 한 건 `429` 응답을 확인하세요. 앱 전환 중에는 완료 성공·거부·429 비율과 API CPU를 모니터링합니다.

현재 기록된 구성은 단일 인스턴스·단일 AZ의 초기 구성으로 자동 수평 확장이나 고가용성 장애 조치가 없습니다.
