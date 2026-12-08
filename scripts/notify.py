# 매 실행 후 결과를 메일로 보냅니다 (GitHub Actions에서 실행, PC 꺼져 있어도 동작)
import json, os, smtplib, ssl, time, urllib.request
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
from email.utils import parsedate_to_datetime, formatdate

KST = timezone(timedelta(hours=9))
EP_URL = "https://api-storage.cloud.toast.com/v1/AUTH_69db659103894b00aa9f8b28aa62fe8e/ep-shopby/81647/all_ep.txt"
SITE = "https://deersseda.github.io/dillik-chatgpt-feed/"
HUB = "https://chatgpt.com/business-hub/bizprof_9924ae80c63881a2885508700b3d85d4/products?activity=history"


def k(dt):
    return dt.astimezone(KST).strftime("%Y-%m-%d %H:%M KST") if dt else "-"


def iso(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def get(url, method="GET"):
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request(url + sep + "x=%d" % time.time(), method=method,
                                 headers={"Cache-Control": "no-cache", "User-Agent": "dillik-feed-bot"})
    return urllib.request.urlopen(req, timeout=30)


now = datetime.now(timezone.utc)
results, problems = [], []

# 1) shopby EP
try:
    lm = parsedate_to_datetime(get(EP_URL, "HEAD").headers["Last-Modified"])
    ok = (now - lm) < timedelta(hours=24)
    results.append(("① shopby EP 생성", "정상" if ok else "이상", "마지막 생성 " + k(lm)))
    if not ok:
        problems.append("shopby EP가 24시간 넘게 갱신되지 않음 → shopby 네이버쇼핑 '사용함' 설정 확인")
except Exception as e:
    results.append(("① shopby EP 생성", "이상", "EP 파일 접근 실패: %s" % e))
    problems.append("shopby EP 파일 접근 실패")

# 2) 변환
build = os.environ.get("BUILD_OUTCOME", "")
st = {}
try:
    with open("public/status.json", encoding="utf-8") as f:
        st = json.load(f)
except Exception:
    pass
if build == "success":
    results.append(("② GitHub Actions 변환", "정상",
                    "상품 %s개 변환 (%s)" % (format(st.get("items", 0), ","), k(iso(st.get("built_at"))))))
else:
    results.append(("② GitHub Actions 변환", "이상", "변환 단계 결과: %s" % (build or "미실행")))
    problems.append("변환 실패 → 실행 로그 확인 (원본 EP 형식 변경 또는 상품 100개 미만 가능성)")

# 3) Pages 게시: 실제 공개 주소에서 새 파일이 보이는지 확인
deploy = os.environ.get("DEPLOY_OUTCOME", "")
live_ok, live_msg = False, ""
if deploy == "success":
    for _ in range(12):
        try:
            live = json.load(get(SITE + "status.json"))
            head = get(SITE + "feed.csv", "HEAD")
            if head.status == 200 and live.get("built_at") == st.get("built_at"):
                live_ok = True
                live_msg = "feed.csv 응답 200, 상품 %s개, 게시본 변환시각 %s" % (
                    format(live.get("items", 0), ","), k(iso(live.get("built_at"))))
                break
            live_msg = "공개 주소에 아직 이전 버전 (변환시각 %s)" % k(iso(live.get("built_at")))
        except Exception as e:
            live_msg = "공개 주소 확인 실패: %s" % e
        time.sleep(10)
if live_ok:
    results.append(("③ GitHub Pages 게시", "정상", live_msg))
else:
    results.append(("③ GitHub Pages 게시", "이상", "배포 결과: %s %s" % (deploy or "미실행", live_msg)))
    problems.append("게시 실패 또는 미반영 → 실행 로그 확인 (그동안 Business Hub는 이전 파일을 계속 사용)")

# 4) Business Hub
results.append(("④ ChatGPT Business Hub 수집", "자동",
                "위 피드 주소를 하루 1회 자동 수집. 수집 결과 화면은 로그인이 필요해 이 메일에서는 확인 불가 → 아래 업로드 내역 링크에서 확인"))

bad = sum(1 for _, s, _ in results if s == "이상")
title = "정상" if bad == 0 else "이상 있음 %d건" % bad
lines = ["[딜릭 ChatGPT 상품 피드 실행 결과] " + ("전체 정상" if bad == 0 else "이상 %d건" % bad),
         "실행: %s (%s)" % (k(now), os.environ.get("EVENT", "")), ""]
lines += ["%s: %s - %s" % r for r in results]
if problems:
    lines += ["", "조치 필요:"] + ["- " + p for p in problems]
lines += ["", "피드 URL: " + SITE + "feed.csv",
          "실행 로그: " + os.environ.get("RUN_URL", ""),
          "Business Hub 업로드 내역: " + HUB,
          "", "이 메일은 GitHub Actions가 자동으로 발송했습니다 (PC 꺼져 있어도 발송)."]
body = "\n".join(lines)
print(body)

user, pw, to = os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASS"), os.environ.get("MAIL_TO")
if not (user and pw and to):
    print("SMTP secret 미설정 - 메일 발송 건너뜀")
    raise SystemExit(0)
m = EmailMessage()
m["From"] = "딜릭 ChatGPT 피드 <%s@naver.com>" % user
m["To"] = to
m["Subject"] = "[딜릭 ChatGPT 피드] 실행 결과 - %s (%s)" % (title, now.astimezone(KST).strftime("%m/%d %H시"))
m["Date"] = formatdate(localtime=False)
m.set_content(body)
with smtplib.SMTP_SSL("smtp.naver.com", 465, context=ssl.create_default_context(), timeout=60) as s:
    s.login(user, pw)
    s.send_message(m)
print("메일 발송 완료 ->", to)
