<?php
// Church Translate — languages on request (viewers -> Bluehost). Public, like feed.php.
//
// A phone says which language it reads, or asks for one the service does not have yet:
// POST {"who": "<the page's random name>", "lang": "pt", "names": true?}. It says so again
// every 20 s while its page is open. The answer is what the service offers now:
//   {"ok": true, "live": true, "on": [...], "speech": [...], "offer": [...], "names": {...}?}
// or {"ok": true, "live": false} when Áron is not taking requests (see ask-store.php).
//
// Áron reads the counts with its next "menu" post to publish.php and shows the operator
// a language somebody asks for. Nothing here turns a language on: only Áron does.
//
// A language counts only if the service has it or offers it, and at most ASK_MAX_WHO
// phones are counted, so nobody can fill the store or ask for what cannot be given.

require __DIR__ . '/config.php';
require_once __DIR__ . '/ask-store.php';
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store, no-cache, must-revalidate');

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') {
    http_response_code(405);
    echo json_encode(['error' => 'POST only']);
    exit;
}

$body = json_decode((string) file_get_contents('php://input', false, null, 0, 512), true);
if (!is_array($body)) $body = [];
$who = is_string($body['who'] ?? null) ? $body['who'] : '';
if (!preg_match('/^[A-Za-z0-9_-]{8,32}$/', $who)) {
    http_response_code(400);
    echo json_encode(['error' => 'who']);
    exit;
}
$lang = ct_ask_codes([$body['lang'] ?? ''], 1);
$lang = $lang ? $lang[0] : '';

[$fp, $asks] = ct_asks_open();
if (!$fp) {
    http_response_code(500);
    echo json_encode(['error' => 'store not writable']);
    exit;
}
$now = time();
$menu = ct_asks_menu($asks, $now);
if (!$menu) {                                   // nobody to ask: nothing is kept
    ct_asks_close($fp);
    echo json_encode(['ok' => true, 'live' => false]);
    exit;
}

ct_asks_prune($asks, $now);
$on    = ct_ask_codes($menu['on'] ?? [], 5);
$offer = ct_ask_codes($menu['offer'] ?? [], ASK_MAX_MENU);
$known = $lang !== '' && (in_array($lang, $on, true) || in_array($lang, $offer, true));
if ($known && (isset($asks['who'][$who]) || count($asks['who']) < ASK_MAX_WHO)) {
    $asks['who'][$who] = [$lang, $now];
} else {
    unset($asks['who'][$who]);                  // it reads every caption, or took its request back
}
ct_asks_close($fp, $asks);

$out = [
    'ok'     => true,
    'live'   => true,
    'on'     => $on,
    'speech' => ct_ask_codes($menu['speech'] ?? [], 5),
    'offer'  => $offer,
];
// The names, when the page asks for them: once, and again when the offer changes.
if (!empty($body['names'])) $out['names'] = (object) ct_ask_names($menu['names'] ?? [], array_merge($on, $offer));
echo json_encode($out, JSON_UNESCAPED_UNICODE);
