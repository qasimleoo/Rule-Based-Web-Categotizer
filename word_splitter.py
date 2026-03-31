"""Compound word splitter - splits 'whoisfreaks' → ['whois', 'freaks']"""

import re
from typing import List, Set


class WordSplitter:

    def __init__(self, extra_words: Set[str] = None):
        self.dictionary = self._build() | (extra_words or set())

    def _build(self) -> Set[str]:
        return {
            "whois","dns","ip","ssl","tls","http","https","ftp","vpn",
            "proxy","cdn","domain","hosting","server","cloud","web",
            "geolocation","geo","location","lookup","trace","traceroute",
            "ping","port","firewall","router","nameserver","registrar",
            "code","coding","dev","developer","programming","software",
            "hardware","stack","overflow","git","hub","lab","bit",
            "bucket","repo","api","sdk","framework","library","module",
            "python","java","javascript","script","ruby","rust","php",
            "react","angular","vue","node","data","database","sql",
            "machine","learning","deep","neural","network","algorithm",
            "crypto","blockchain","token","cyber","security","hack",
            "hacker","bug","debug","test","deploy","build","docker",
            "kubernetes","linux","android","ios","seo","analytics",
            "crawl","crawler","scrape","scan","scanner","monitor",
            "tool","tools","free","online","check","checker","validate",
            "validator","generate","generator","convert","search","engine",
            "news","daily","times","post","herald","tribune","gazette",
            "journal","chronicle","report","press","media","headline",
            "sport","sports","score","scores","game","games","play",
            "player","team","league","match","football","soccer",
            "basketball","baseball","hockey","tennis","cricket","nba",
            "nfl","mlb","nhl","fifa","athlete","fitness","gym",
            "shop","shopping","store","buy","sell","deal","deals",
            "price","cheap","discount","coupon","sale","market",
            "product","cart","checkout","order","shipping","retail",
            "learn","course","school","academy","university","college",
            "student","study","tutor","tutorial","lesson","education",
            "movie","film","music","song","video","stream","streaming",
            "watch","show","anime","manga","comic","gaming","gamer",
            "bank","finance","stock","invest","trade","trading","money",
            "loan","mortgage","credit","insurance","wallet","exchange",
            "health","medical","doctor","hospital","clinic","symptom",
            "disease","treatment","therapy","pharmacy","wellness",
            "travel","hotel","flight","airline","booking","vacation",
            "resort","cruise","destination","tourism",
            "food","recipe","cook","cooking","kitchen","chef",
            "restaurant","cafe","menu","meal","cuisine",
            "social","community","forum","chat","friend","follow",
            "profile","feed","message","group","member",
            "government","federal","senate","congress","law","vote",
            "top","hot","big","max","pro","super","mega","mini",
            "fast","quick","easy","smart","best","good","great",
            "cool","fresh","prime","elite","hub","lab","box","pad",
            "bay","base","camp","spot","zone","land","space","city",
            "world","point","site","page","home","live","link","net",
            "info","line","list","real","high","star","fire","rock",
            "freak","freaks","guru","ninja","wizard","master","expert",
        }

    def split(self, compound: str) -> List[str]:
        compound = compound.lower().strip()
        if not compound or len(compound) <= 2:
            return [compound] if compound else []
        if compound in self.dictionary:
            return [compound]
        n = len(compound)
        best = [None] * (n + 1)
        best[0] = ([], 0)
        for i in range(1, n + 1):
            if best[i-1] is not None:
                prev, score = best[i-1]
                cand = (prev + [compound[i-1:i]], score)
                if best[i] is None or cand[1] > best[i][1]:
                    best[i] = cand
            for wl in range(2, min(i+1, 20)):
                s = i - wl
                w = compound[s:i]
                if w in self.dictionary and best[s] is not None:
                    prev, score = best[s]
                    ns = score + wl
                    cand = (prev + [w], ns)
                    if best[i] is None or ns > best[i][1]:
                        best[i] = cand
        if best[n]:
            words, score = best[n]
            if score / n > 0.5:
                return [w for w in words if len(w) > 1] or [compound]
        return [compound]

    def split_domain(self, domain: str) -> List[str]:
        parts = re.split(r'[\-_.]', domain.lower())
        result = []
        for p in parts:
            if p:
                result.extend(self.split(p))
        return result