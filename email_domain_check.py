#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Email domain validator (MVP + удобства):

Функциональность:
- принимает список email (файл / stdin / аргументы)
- проверяет домен (DNS A/AAAA + SOA)
- проверяет MX (учтён Null MX: MX 0 .)
- делает SMTP handshake (RCPT TO) без отправки письма (DATA не используется)
- выводит:
  status: «домен валиден» / «домен отсутствует» / «MX-записи отсутствуют или некорректны»
  + smtp_status: smtp ok / smtp rejected / smtp blocked / smtp unknown

Примечание:
- SMTP-проверка best-effort: многие провайдеры блокируют/искажают RCPT-проверки (anti-enumeration).

Зависимости:
  pip install dnspython
Опционально (progress bar):
  pip install tqdm
"""

import argparse
import csv
import json
import re
import socket
import smtplib
from dataclasses import dataclass, asdict
from typing import List, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed

import dns.resolver
import dns.exception

try:
    from tqdm import tqdm
    HAS_TQDM = True
except ImportError:
    HAS_TQDM = False


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass
class Result:
    email: str
    status: str               
    domain: str = ""
    mx_status: str = ""
    smtp_status: str = ""
    mx_host_used: str = ""
    details: str = ""


def parse_emails(lines: List[str]) -> List[str]:
    """Парсим email из строк (поддержка пробелов/запятых). Игнорируем пустые и комменты (#...)."""
    emails: List[str] = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = re.split(r"[,\s]+", line)
        for p in parts:
            p = p.strip()
            if p:
                emails.append(p)
    return emails


def domain_exists(domain: str, timeout: float = 4.0) -> bool:
    """
    Проверяем существование домена через DNS:
    - A/AAAA (быстро)
    - SOA (если нет A/AAAA)
    """
    resolver = dns.resolver.Resolver()
    resolver.lifetime = timeout

    for rtype in ("A", "AAAA"):
        try:
            resolver.resolve(domain, rtype)
            return True
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers, dns.exception.Timeout):
            continue
        except Exception:
            continue

    try:
        resolver.resolve(domain, "SOA")
        return True
    except dns.resolver.NXDOMAIN:
        return False
    except Exception:
        # лучше не делать ложный negative
        return True


def get_mx_hosts(domain: str, timeout: float = 4.0) -> List[Tuple[int, str]]:
    """
    Возвращает список MX [(priority, host)] отсортированный.
    Учтён Null MX: MX 0 .  (RFC 7505) -> считаем, что MX отсутствуют.
    """
    resolver = dns.resolver.Resolver()
    resolver.lifetime = timeout
    try:
        answers = resolver.resolve(domain, "MX")
        mx: List[Tuple[int, str]] = []

        for r in answers:
            exchange = str(r.exchange).strip()

            # Null MX (точка) => домен не принимает почту
            if exchange == ".":
                continue

            host = exchange.rstrip(".")
            if not host:
                continue

            mx.append((int(r.preference), host))

        mx.sort(key=lambda x: x[0])
        return mx
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers, dns.exception.Timeout):
        return []
    except Exception:
        return []


def smtp_handshake_check(email: str, mx_host: str, timeout: float = 6.0) -> Tuple[str, str]:
    """
    SMTP handshake best-effort:
    EHLO/HELO -> MAIL FROM -> RCPT TO
    DATA не используется, письмо не отправляется.
    """
    domain = email.split("@", 1)[1]
    helo_name = f"check.{domain}"

    try:
        socket.setdefaulttimeout(timeout)

        server = smtplib.SMTP(mx_host, 25, timeout=timeout)
        server.set_debuglevel(0)

        code, _ = server.ehlo()
        if code >= 400:
            code, _ = server.helo(helo_name)

        server.mail("validator@localhost")
        code, rcpt_msg = server.rcpt(email)

        try:
            server.quit()
        except Exception:
            pass

        if 200 <= code < 300:
            return "smtp ok", f"RCPT accepted ({code})"

        if 500 <= code < 600:
            text = (rcpt_msg or b"").decode(errors="ignore").lower()
            if "spam" in text or "blocked" in text or "policy" in text:
                return "smtp blocked", f"blocked/policy ({code})"
            # многие серверы не пишут "user unknown" явно
            return "smtp rejected", f"rejected ({code})"

        if 400 <= code < 500:
            return "smtp unknown", f"temporary/greylist ({code})"

        return "smtp unknown", f"unexpected code ({code})"

    except (smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected, smtplib.SMTPHeloError) as e:
        return "smtp unknown", f"connect/helo issue: {e}"
    except (socket.timeout, TimeoutError) as e:
        return "smtp unknown", f"timeout: {e}"
    except OSError as e:
        return "smtp unknown", f"os/network error: {e}"
    except Exception as e:
        return "smtp unknown", f"error: {e}"


def check_one(email: str, dns_timeout: float, smtp_timeout: float, do_smtp: bool) -> Result:
    """Проверка одного email."""
    if not EMAIL_RE.match(email):
        return Result(
            email=email,
            status="домен отсутствует",
            details="некорректный формат email"
        )

    domain = email.split("@", 1)[1].lower()

    if not domain_exists(domain, timeout=dns_timeout):
        return Result(
            email=email,
            status="домен отсутствует",
            domain=domain,
            mx_status="MX отсутствуют или некорректны",
            smtp_status="smtp unknown",
            details="NXDOMAIN/does not resolve"
        )

    mx = get_mx_hosts(domain, timeout=dns_timeout)
    if not mx:
        return Result(
            email=email,
            status="MX-записи отсутствуют или некорректны",
            domain=domain,
            mx_status="MX отсутствуют или некорректны",
            smtp_status="smtp unknown",
            details="no MX records (including possible Null MX)"
        )

    # MX есть => по требуемому статусу домен валиден
    mx_host = mx[0][1]
    mx_status = "MX ok"

    if not do_smtp:
        return Result(
            email=email,
            status="домен валиден",
            domain=domain,
            mx_status=mx_status,
            smtp_status="smtp unknown",
            mx_host_used=mx_host,
            details=f"mx={mx_host}; smtp skipped"
        )

    smtp_status, details = smtp_handshake_check(email, mx_host, timeout=smtp_timeout)
    return Result(
        email=email,
        status="домен валиден",
        domain=domain,
        mx_status=mx_status,
        smtp_status=smtp_status,
        mx_host_used=mx_host,
        details=f"mx={mx_host}; {details}"
    )


def output_results(results: List[Result], fmt: str, output_file: Optional[str]):
    """Вывод результатов."""
    out = open(output_file, "w", encoding="utf-8") if output_file else None
    try:
        if fmt == "json":
            payload = [asdict(r) for r in results]
            text = json.dumps(payload, ensure_ascii=False, indent=2)
            if out:
                out.write(text + "\n")
            else:
                print(text)

        elif fmt == "csv":
            f = out if out else None
            if f is None:
                # печатаем CSV в stdout
                import sys
                f = sys.stdout
            writer = csv.DictWriter(
                f,
                fieldnames=["email", "status", "domain", "mx_status", "smtp_status", "mx_host_used", "details"],
            )
            writer.writeheader()
            for r in results:
                writer.writerow(asdict(r))

        else:  # tsv
            f = out if out else None
            if f is None:
                import sys
                f = sys.stdout
            # TSV удобно вставлять в Excel/Sheets
            f.write("email\tstatus\tdomain\tmx_status\tsmtp_status\tmx_host_used\tdetails\n")
            for r in results:
                f.write(
                    f"{r.email}\t{r.status}\t{r.domain}\t{r.mx_status}\t{r.smtp_status}\t{r.mx_host_used}\t{r.details}\n"
                )

    finally:
        if out:
            out.close()


def main():
    ap = argparse.ArgumentParser(description="Email: domain + MX + SMTP handshake (best-effort)")
    ap.add_argument("-i", "--input", help="Файл со списком email (если нет — читаем stdin/аргументы)")
    ap.add_argument("emails", nargs="*", help="Email адреса (если не указан -i)")
    ap.add_argument("--dns-timeout", type=float, default=4.0)
    ap.add_argument("--smtp-timeout", type=float, default=6.0)
    ap.add_argument("--no-smtp", action="store_true", help="Пропустить SMTP handshake")
    ap.add_argument("--threads", type=int, default=1, help="Потоки (1 = без параллельности)")
    ap.add_argument("--format", choices=["tsv", "csv", "json"], default="tsv")
    ap.add_argument("-o", "--output", help="Файл вывода (если не задан — stdout)")
    ap.add_argument("--progress", action="store_true", help="Показать прогресс (если установлен tqdm)")
    args = ap.parse_args()

    # Сбор email
    if args.input:
        with open(args.input, "r", encoding="utf-8") as f:
            emails = parse_emails(f.read().splitlines())
    elif args.emails:
        emails = parse_emails(args.emails)
    else:
        import sys
        emails = parse_emails(sys.stdin.read().splitlines())

    if not emails:
        print("No emails provided.")
        return

    do_smtp = not args.no_smtp
    results: List[Result] = [None] * len(emails)  # type: ignore

    # Поддержка прогресса
    use_progress = args.progress and HAS_TQDM and len(emails) > 1

    if args.threads and args.threads > 1 and len(emails) > 1:
        with ThreadPoolExecutor(max_workers=args.threads) as ex:
            futures = {
                ex.submit(check_one, email, args.dns_timeout, args.smtp_timeout, do_smtp): idx
                for idx, email in enumerate(emails)
            }

            iterator = as_completed(futures)
            if use_progress:
                iterator = tqdm(iterator, total=len(futures), desc="Проверка", unit="email")

            for fut in iterator:
                idx = futures[fut]
                try:
                    results[idx] = fut.result()
                except Exception as e:
                    results[idx] = Result(email=emails[idx], status="домен отсутствует", details=f"unexpected error: {e}")
    else:
        iterator = range(len(emails))
        if use_progress:
            iterator = tqdm(iterator, total=len(emails), desc="Проверка", unit="email")
        for i in iterator:
            results[i] = check_one(emails[i], args.dns_timeout, args.smtp_timeout, do_smtp)

    output_results(results, args.format, args.output)


if __name__ == "__main__":
    main()
