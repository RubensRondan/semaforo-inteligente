SELECT
    e.id AS experimento,
    e.tipo,
    e.cenario,
    COUNT(d.id) AS total_leituras,
    COUNT(DISTINCT d.via) AS total_vias,
    r.fila_media,
    r.vazao
FROM experimento e
LEFT JOIN decisao d
    ON e.id = d.experimento_id
LEFT JOIN resultado r
    ON e.id = r.experimento_id
WHERE e.tipo = 'SIMULACAO'
GROUP BY e.id, e.tipo, e.cenario, r.fila_media, r.vazao
ORDER BY e.id DESC;