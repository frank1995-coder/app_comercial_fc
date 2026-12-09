-- core.guia_comercial  <- ref.guia_comercial  (reconstrucción completa)
DELETE FROM core.guia_comercial;
INSERT INTO core.guia_comercial
SELECT * EXCLUDE (_cargado_en) FROM ref.guia_comercial;
