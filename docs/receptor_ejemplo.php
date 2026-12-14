<?php
// Receptor de ejemplo (PHP) para la web de la FIME. Hace lo mismo que receptor_ejemplo.py.
// Para el ejemplo guarda en un archivo; en la web real usa su base de datos (código único).
//
//   1. Lee el cuerpo TAL CUAL llegó y calcula HMAC-SHA256 con el secreto compartido.
//   2. Lo compara, en tiempo constante, con la cabecera X-FIME-Signature (401 si no coincide).
//   3. Guarda cada documento por su "codigo" (inserta o actualiza).
//   4. Una cancelación es definitiva: un documento cancelado nunca vuelve a vigente.
//   5. Responde 200 solo si guardó todo; si no, el sistema reintenta el lote completo.

$secreto = getenv('FIME_SYNC_SECRET');
$cuerpo = file_get_contents('php://input');
$recibida = $_SERVER['HTTP_X_FIME_SIGNATURE'] ?? '';

if (!hash_equals(hash_hmac('sha256', $cuerpo, $secreto), $recibida)) {
    http_response_code(401);
    exit('firma inválida');
}

$lote = json_decode($cuerpo, true);
if (!is_array($lote) || !isset($lote['documentos']) || !is_array($lote['documentos'])) {
    http_response_code(400);
    exit('cuerpo inválido');
}

$archivo = __DIR__ . '/documentos.json';
$guardados = is_file($archivo) ? json_decode(file_get_contents($archivo), true) : [];
foreach ($lote['documentos'] as $documento) {
    $codigo = $documento['codigo'];
    if (!empty($guardados[$codigo]['cancelado'])) {
        continue; // cancelado es definitivo: un mensaje viejo no lo "revive"
    }
    $guardados[$codigo] = $documento;
}
file_put_contents(
    $archivo,
    json_encode($guardados, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT),
    LOCK_EX
);
echo 'ok';
