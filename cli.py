"""Command-line tool."""

import argparse, sys, json, csv, time
from rule_engine import RuleEngine


def main():
    p = argparse.ArgumentParser(description='URL Categorizer CLI')
    p.add_argument('--url', '-u')
    p.add_argument('--file', '-f')
    p.add_argument('--stdin', action='store_true')
    p.add_argument('--interactive', '-i', action='store_true')
    p.add_argument('--debug', '-d', action='store_true')
    p.add_argument('--format', choices=['text','json','csv','table'], default='text')
    p.add_argument('--output', '-o')
    args = p.parse_args()

    if not any([args.url, args.file, args.stdin, args.interactive]):
        p.print_help()
        sys.exit(1)

    engine = RuleEngine()

    if args.interactive:
        print("URL Categorizer | :quit :debug :stats")
        dbg = args.debug
        while True:
            try:
                inp = input("URL> ").strip()
            except (KeyboardInterrupt, EOFError):
                break
            if inp in (':quit', ':q'):
                break
            if inp == ':debug':
                dbg = not dbg
                print(f"  Debug: {'ON' if dbg else 'OFF'}")
                continue
            if inp == ':stats':
                print(json.dumps(engine.stats(), indent=2, default=str))
                continue
            if not inp:
                continue
            if dbg:
                d = engine.debug_url(inp)
                print(f"  SLD: {d['sld']} | Split: {d['split_tokens']}")
                print(f"  Known: {d['known_domain']} | TLD: {d['tld_hint']}")
                for cat, matches in d['keyword_matches'].items():
                    print(f"  +{cat}: {matches}")
                for cat, matches in d['negative_matches'].items():
                    print(f"  -{cat}: {matches}")
            r = engine.categorize(inp)
            print(f"  -> {r['category']} ({r['confidence']:.3f}) [{r['method']}] {r['latency_ms']:.1f}ms\n")
        return

    urls = []
    if args.url:
        urls = [args.url]
    elif args.file:
        with open(args.file) as f:
            urls = [l.strip() for l in f if l.strip() and not l.startswith('#')]
    elif args.stdin:
        urls = [l.strip() for l in sys.stdin if l.strip()]

    if args.debug:
        for u in urls:
            d = engine.debug_url(u)
            print(f"\n{'='*55}")
            print(f"  {u}")
            print(f"  SLD: {d['sld']} | Split: {d['split_tokens']}")
            print(f"  Known: {d['known_domain']}")
            r = d['result']
            print(f"  -> {r['category']} ({r['confidence']:.3f})")
        return

    results = engine.batch_categorize(urls)

    if args.format == 'table':
        print(f"\n{'URL':<45} {'CATEGORY':<18} {'CONF':<7} {'METHOD'}")
        print(f"{'─'*45} {'─'*18} {'─'*7} {'─'*20}")
        for r in results:
            print(f"{r['url'][:44]:<45} {r['category']:<18} "
                f"{r['confidence']:<7.3f} {r.get('method','')}")
    elif args.format == 'json':
        out = json.dumps(results, indent=2)
        (open(args.output,'w') if args.output else sys.stdout).write(out)
    elif args.format == 'csv':
        f = open(args.output, 'w', newline='') if args.output else sys.stdout
        w = csv.writer(f)
        w.writerow(['url','category','confidence','method'])
        for r in results:
            w.writerow([r['url'], r['category'], r['confidence'], r.get('method','')])
    else:
        for r in results:
            print(f"  {r['url'][:50]:50s} -> {r['category']:15s} ({r['confidence']:.3f})")


if __name__ == '__main__':
    main()