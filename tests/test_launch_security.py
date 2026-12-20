"""Deterministic tests with no external network, real local archive data and hosted kill switch."""
import io
import socket
import zipfile
from types import SimpleNamespace

import pytest

from app.products.shared import safety, website
from app.products.sheetu.office import archive, OfficeError


def dns_result(ip):
    return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))]


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.1", "169.254.169.254", "100.100.100.200",
                                "168.63.129.16", "::1", "fc00::1", "::ffff:127.0.0.1", "64:ff9b::a00:1"])
def test_private_and_metadata_destinations_are_never_contacted(monkeypatch, ip):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: dns_result(ip))
    monkeypatch.setattr(safety, "_pool", lambda *a: pytest.fail("connected to blocked IP"))
    assert safety.fetch("https://host.example/").error == "unsafe"
    monkeypatch.setattr(socket, "create_connection", lambda *a, **kw: pytest.fail("TLS probe connected"))
    assert website.ssl_days_left("host.example") is None


def test_fetch_pins_ip_and_keeps_tls_hostname(monkeypatch):
    resolved = []
    def resolve(host, *a, **kw):
        resolved.append(host)
        return dns_result("8.8.8.8") if len(resolved) == 1 else dns_result("127.0.0.1")
    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    class Pool:
        def __init__(self, **kwargs):
            assert kwargs["host"] == "8.8.8.8"
            assert kwargs["server_hostname"] == kwargs["assert_hostname"] == "example.com"
        def request(self, method, target, **kw):
            assert method == "GET" and target == "/path?q=1"
            assert kw["headers"]["Host"] == "example.com"
            assert kw["redirect"] is False and kw["retries"] is False
            return SimpleNamespace(status=200, headers={"content-type": "text/plain"},
                                   read=lambda *a, **kw: b"ok", close=lambda: None)
        def close(self): pass
    monkeypatch.setattr(safety.urllib3, "HTTPSConnectionPool", Pool)
    result = safety.fetch("https://example.com/path?q=1")
    assert result.text == "ok" and resolved == ["example.com"]


@pytest.mark.parametrize("location", ["http://private.example/", "http://public.example:8080/", "file:///etc/passwd"])
def test_redirects_revalidate_before_connecting(monkeypatch, location):
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **kw: dns_result(
        "127.0.0.1" if host == "private.example" else "8.8.8.8"))
    calls = []
    class Pool:
        def request(self, *a, **kw):
            return SimpleNamespace(status=302, headers={"location": location}, close=lambda: None)
        def close(self): pass
    def pool(*a):
        calls.append(a)
        return Pool()
    monkeypatch.setattr(safety, "_pool", pool)
    assert safety.fetch("https://public.example/").error == "unsafe"
    assert len(calls) == 1


def test_tls_probe_uses_pinned_numeric_address(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: dns_result("8.8.8.8"))
    class Sock:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def getpeercert(self): return {"notAfter": "Jan 1 00:00:00 2030 GMT"}
    def connect(addr, **kw):
        assert addr == ("8.8.8.8", 443)
        return Sock()
    class Context:
        def wrap_socket(self, sock, server_hostname):
            assert server_hostname == "example.com"
            return sock
    monkeypatch.setattr(socket, "create_connection", connect)
    monkeypatch.setattr(website.ssl, "create_default_context", Context)
    assert website.ssl_days_left("example.com") is not None


def zip_data(entries):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, content in entries:
            z.writestr(name, content)
    return data.getvalue()


def test_zip_bomb_rejected_before_office_reader(client, monkeypatch):
    from app.products.sheetu import office_agent as oa
    data = zip_data([("xl/worksheets/sheet1.xml", b"A" * (2 * 1024 * 1024))])
    f = client.post("/api/office/files", json={"name": "bomb.xlsx", "size": len(data)}).json()
    assert client.put(f"/api/office/files/{f['id']}/chunk?offset=0", content=data).status_code == 200
    monkeypatch.setattr(oa.office, "kind_of", lambda path: pytest.fail("Office parser reached"))
    result = client.post(f"/api/office/files/{f['id']}/done").json()
    assert result["status"] == "error" and "expansion limits" in result["error"]
    from app.core.db import _SessionLocal
    from app.domain.models import OfficeFile
    from pathlib import Path
    with _SessionLocal() as db:
        assert not Path(db.query(OfficeFile).one().path).exists()


@pytest.mark.parametrize("cap,limit,entries", [
    ("MAX_ARCHIVE_ENTRIES", 1, [("a", b"a"), ("b", b"b")]),
    ("MAX_EXPANDED_BYTES", 10, [("a", b"123456"), ("b", b"123456")]),
])
def test_archive_limits(tmp_path, monkeypatch, cap, limit, entries):
    monkeypatch.setattr(archive, cap, limit)
    p = tmp_path / "test.docx"
    p.write_bytes(zip_data(entries))
    with pytest.raises(OfficeError, match="expansion limits"):
        archive.validate_archive(p)


def test_upload_chunk_bounded_with_or_without_length(client, monkeypatch):
    from app.products.sheetu import office_agent as oa
    monkeypatch.setattr(oa, "CHUNK_MAX", 4)
    f = client.post("/api/office/files", json={"name": "small.csv", "size": 10}).json()
    url = f"/api/office/files/{f['id']}/chunk?offset=0"
    assert client.put(url, content=b"12345").status_code == 413
    assert client.put(url, content=iter([b"123", b"45"])).status_code == 413
    assert client.get(f"/api/office/files/{f['id']}").json()["received"] == 0


def test_kill_switch_blocks_existing_connector_jobs(client, monkeypatch):
    from app.products.dbaba import database
    from app.core.db import _SessionLocal
    from app.domain.models import Connector, ConnectorJob
    monkeypatch.setenv("DB_AREA_LOCK", "off")
    monkeypatch.setenv("DB_CONNECT", "on")
    created = client.post("/api/connectors", json={"name": "Existing"}).json()
    headers = {"Authorization": "Bearer " + created["token"]}
    assert client.post("/api/connector/hello", headers=headers, json={}).status_code == 200
    monkeypatch.setenv("DB_CONNECT", "off")
    assert client.post("/api/connector/hello", headers=headers, json={}).status_code == 503
    assert client.post("/api/connector/poll", headers=headers).status_code == 503
    with _SessionLocal() as db:
        connector = db.get(Connector, created["connector"]["id"])
        assert database.claim(db, connector) == []
        with pytest.raises(database.DatabaseError, match="disabled"):
            database.queue(db, connector, "schema")
        assert all(j.status == "queued" for j in db.query(ConnectorJob).all())


def test_kill_switch_stops_scheduled_reports_and_delivery(monkeypatch):
    from app.services import db_reports
    from app.domain.models import dumps
    from datetime import datetime
    monkeypatch.setenv("DB_CONNECT", "off")
    db = SimpleNamespace(get=lambda *a: SimpleNamespace(status="online"), commit=lambda: None)
    agent = SimpleNamespace(id=1, inputs=dumps({"connector_id": 1, "sql": "SELECT 1"}))
    monkeypatch.setattr(db_reports.dbagent, "queue", lambda *a, **kw: pytest.fail("job queued"))
    monkeypatch.setattr(db_reports, "mailer", lambda: pytest.fail("report sent"))
    db_reports._run_db_report(db, agent)
    db_reports._after_db_job(db, SimpleNamespace(agent_id=1, status="done", file_path="report.csv"))


def test_mixed_dns_response_is_refused(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: dns_result("8.8.8.8") + dns_result("10.0.0.1"))
    monkeypatch.setattr(safety, "_pool", lambda *a: pytest.fail("mixed DNS response connected"))
    assert safety.fetch("https://example.com/").error == "unsafe"


def test_disabled_direct_worker_cannot_open_db(monkeypatch):
    from app.products.shared import direct

    monkeypatch.setenv("DB_CONNECT", "off")
    monkeypatch.setattr(direct, "public_ip", lambda *a: pytest.fail("contacted database"))
    with pytest.raises(direct.DirectError, match="disabled"):
        direct._open({"host": "db.example", "type": "mysql"})
