"""REST API Server."""

from flask import Flask, request, jsonify
import argparse
from rule_engine import RuleEngine

app = Flask(__name__)
engine: RuleEngine = None


@app.route('/categorize', methods=['POST'])
def categorize_post():
    data = request.get_json()
    if not data:
        return jsonify({"error": "No JSON body"}), 400
    if 'url' in data:
        return jsonify(engine.categorize(data['url']))
    if 'urls' in data:
        results = engine.batch_categorize(data['urls'][:1000])
        return jsonify({"count": len(results), "results": results})
    return jsonify({"error": "Provide 'url' or 'urls'"}), 400


@app.route('/categorize', methods=['GET'])
def categorize_get():
    url = request.args.get('url')
    if not url:
        return jsonify({"error": "Provide ?url="}), 400
    return jsonify(engine.categorize(url))


@app.route('/debug', methods=['GET'])
def debug():
    url = request.args.get('url')
    if not url:
        return jsonify({"error": "Provide ?url="}), 400
    return jsonify(engine.debug_url(url))


@app.route('/add-domain', methods=['POST'])
def add_domain():
    data = request.get_json() or {}
    if 'domain' not in data or 'category' not in data:
        return jsonify({"error": "Provide domain and category"}), 400
    return jsonify(engine.add_domain(data['domain'], data['category']))


@app.route('/add-keyword', methods=['POST'])
def add_keyword():
    data = request.get_json() or {}
    if 'keyword' not in data or 'category' not in data:
        return jsonify({"error": "Provide keyword and category"}), 400
    return jsonify(engine.add_keyword(
        data['keyword'], data['category'],
        data.get('weight', 3.0), data.get('is_negative', False)
    ))


@app.route('/feedback', methods=['POST'])
def feedback():
    data = request.get_json() or {}
    if 'url' not in data or 'correct' not in data:
        return jsonify({"error": "Provide url and correct"}), 400
    engine.submit_feedback(data['url'], data['correct'], data.get('predicted'))
    return jsonify({"status": "recorded"})


@app.route('/apply-feedback', methods=['POST'])
def apply_fb():
    count = engine.apply_feedback()
    return jsonify({"applied": count})


@app.route('/stats', methods=['GET'])
def stats():
    return jsonify(engine.stats())


@app.route('/health', methods=['GET'])
def health():
    return jsonify({"status": "ok"})


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--port', type=int, default=5000)
    p.add_argument('--host', default='0.0.0.0')
    args = p.parse_args()
    engine = RuleEngine()
    print(f"[API] http://{args.host}:{args.port}")
    app.run(host=args.host, port=args.port)