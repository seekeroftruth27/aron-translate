<?php
// Church Translate — feed endpoint (Bluehost -> viewers). Public read: captions
// are meant for the room, so no token. The viewer polls this ~1x/second with
// ?since=<rev>; when nothing has changed the response is a tiny {"changed":false}
// so a quiet service costs almost nothing.

require __DIR__ . '/config.php';
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store, no-cache, must-revalidate');

$since = isset($_GET['since']) ? (int) $_GET['since'] : -1;

// The page's own settings, all optional in config.php: its heading (SITE_TITLE), the
// languages its readers pick from, as buttons from the start (SITE_LANGS), and those they
// can listen to (SITE_SPEECH). Sent with every full answer, so a change shows at once.
function ct_codes($name) {
    if (!defined($name)) return [];
    $out = [];
    foreach (explode(',', (string) constant($name)) as $c) {
        $c = strtolower(trim($c));
        if (preg_match('/^[a-z]{2,3}(-[a-z0-9]{2,8})?$/', $c) && !in_array($c, $out, true)) $out[] = $c;
    }
    return array_slice($out, 0, 5);
}
$site = [
    'title'  => defined('SITE_TITLE') ? trim((string) SITE_TITLE) : '',
    'langs'  => ct_codes('SITE_LANGS'),
    'speech' => ct_codes('SITE_SPEECH'),
];

$store = ['epoch' => 0, 'rev' => 0, 'segs' => []];
if (is_file(STORE_FILE)) {
    $d = json_decode((string) file_get_contents(STORE_FILE), true);
    if (is_array($d) && isset($d['segs'])) $store = $d;
}

if ($since === (int) $store['rev']) {
    echo json_encode(['changed' => false, 'rev' => $store['rev'], 'epoch' => $store['epoch']]);
    exit;
}

// The source words and their times (src, t) stay in the store for the archive;
// viewers don't need them, so they aren't sent on every poll.
$segs = array_map(function ($s) { unset($s['src'], $s['t']); return $s; }, (array) $store['segs']);
echo json_encode([
    'changed' => true,
    'rev'     => $store['rev'],
    'epoch'   => $store['epoch'],
    'segs'    => $segs,
    'site'    => $site,
], JSON_UNESCAPED_UNICODE);
