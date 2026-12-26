"""Fixed-site bot-password client. Never retry a write implicitly."""
import getpass
import os
import time
import requests
from bot import API


class Wiki:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "HRbotWikiComment/1.0.0 (https://fa.wikipedia.org/wiki/User:HRBot)"
        self.token = None
        self.rights = set()

    def call(self, action="query", **params):
        args = dict(action=action, format="json", formatversion=2, maxlag=5, **params)
        if self.token:
            args.update({"assert": "user", "assertuser": "HRBot"})
        body = {"params": args} if action == "query" else {"data": args}
        res = self.session.request("GET" if action == "query" else "POST", API,
                                   timeout=60, allow_redirects=False, **body)
        if res.status_code != 200:
            raise RuntimeError("HTTP " + str(res.status_code))
        data = res.json()
        if "error" in data or "warnings" in data:
            code = data.get("error", {}).get("code", "API warning")
            if action == "edit":
                raise RuntimeError(f"{code} on {params.get('title', '?')}")
            raise RuntimeError(code)
        return data

    def login(self):
        name = os.environ.get("HRBOT_LOGIN") or input("HRBot@… ").strip()
        if not name.startswith("HRBot@") or not name[6:]:
            raise ValueError("BotPassword username required")
        token = self.call(meta="tokens", type="login")["query"]["tokens"]["logintoken"]
        secret = os.environ.get("HRBOT_PASSWORD") or getpass.getpass("BotPassword: ")
        result = self.call("login", lgname=name, lgpassword=secret, lgtoken=token)
        if result["login"]["result"] != "Success":
            raise RuntimeError("Login failed")
        q = self.call(meta="userinfo|tokens", uiprop="rights", type="csrf")["query"]
        if q["userinfo"]["name"] != "HRBot" or "edit" not in q["userinfo"]["rights"]:
            raise RuntimeError("Wrong account or missing edit right")
        self.rights = set(q["userinfo"]["rights"])
        self.token = q["tokens"]["csrftoken"]

    def pages(self, namespace, prefix):
        more = {}
        while True:
            data = self.call(list="allpages", apnamespace=namespace, apprefix=prefix,
                             aplimit=100, **more)
            yield from (p["title"] for p in data["query"]["allpages"])
            more = data.get("continue")
            if not more:
                break

    def read(self, title):
        p = self.call(titles=title, prop="info|revisions", rvslots="main",
                      rvprop="ids|content|timestamp")["query"]["pages"][0]
        if p["title"] != title or "invalid" in p or "redirect" in p:
            raise ValueError(title)
        if "missing" in p:
            return dict(rev=0, text="")
        r = p["revisions"][0]
        return dict(rev=r["revid"], text=r["slots"]["main"]["content"], timestamp=r["timestamp"])

    def edit(self, title, before, text, summary):
        return self.edit_verified(title, before, text, summary, None)

    def edit_verified(self, title, before, text, summary, verify):
        if not self.token:
            raise RuntimeError("Login required")
        guard = dict(nocreate=1, baserevid=before["rev"]) if before["rev"] else dict(createonly=1)
        time.sleep(5)
        if verify:
            verify()
        result = self.call("edit", title=title, text=text, summary=summary, token=self.token,
                           bot=1, watchlist="nochange", **guard)["edit"]
        if result["result"] != "Success":
            raise RuntimeError("Edit rejected")
        return result["newrevid"]
