"""
Paso 2 — Preprocesamiento: lee la edición para el VAE generada en el paso 1
(data/<version>-vae/: textures/ + nodes.jsonl), arma los tensores de imagen RGBA
16x16 y los vectores de condición (mean_rgb, is_head, is_brick, is_planks) respetando
el split del catálogo. Guarda los TensorDatasets en data/tensors/.

Trabajo Práctico Integrador - Redes Neuronales Profundas - UTN FRM
"""
