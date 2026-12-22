"""Constante CSS — thème sombre pour Swagger UI (voir main.py § piège root_path/uvicorn)."""

DARK_CSS = """<style>
body{background:#0f1117!important;color:#e2e8f0!important}
.swagger-ui{background:#0f1117!important;color:#e2e8f0!important}
.swagger-ui .topbar{background:#161b27!important}
.swagger-ui .info .title,.swagger-ui .info h2,.swagger-ui .info h3{color:#a78bfa!important}
.swagger-ui .info p,.swagger-ui .info li{color:#e2e8f0!important}
.swagger-ui .info .base-url{color:#8892a4!important}
.swagger-ui .scheme-container{background:#0f1117!important;box-shadow:none!important}
.swagger-ui .schemes>label{color:#8892a4!important}
.swagger-ui .opblock-tag{color:#e2e8f0!important;
border-color:#2a3040!important;background:#0f1117!important}
.swagger-ui .opblock{border-color:#2a3040!important;
background:#161b27!important;margin-bottom:4px!important}
.swagger-ui .opblock .opblock-summary{background:#1e2535!important;border-color:#2a3040!important}
.swagger-ui .opblock .opblock-summary-description,
.swagger-ui .opblock .opblock-summary-path{color:#e2e8f0!important}
.swagger-ui .opblock-description-wrapper p,
.swagger-ui .opblock-external-docs-wrapper p{color:#e2e8f0!important}
.swagger-ui .opblock-body{background:#0f1117!important}
.swagger-ui .opblock-section-header{background:#161b27!important;border-color:#2a3040!important}
.swagger-ui .opblock-section-header h4{color:#e2e8f0!important}
.swagger-ui .parameters-col_description p{color:#e2e8f0!important}
.swagger-ui .parameter__name{color:#e2e8f0!important}
.swagger-ui .parameter__type{color:#a78bfa!important}
.swagger-ui table{background:#0f1117!important}
.swagger-ui table thead tr th{background:#1e2535!important;
color:#8892a4!important;border-color:#2a3040!important}
.swagger-ui table tbody tr td{background:#0f1117!important;
color:#e2e8f0!important;border-color:#2a3040!important}
.swagger-ui input[type=text],.swagger-ui input[type=password],
.swagger-ui textarea,.swagger-ui select{background:#161b27!important;
border-color:#2a3040!important;color:#e2e8f0!important}
.swagger-ui .tab li,.swagger-ui .tab li span{color:#8892a4!important}
.swagger-ui .tab li.tabitem.active span{color:#a78bfa!important}
.swagger-ui .btn{color:#e2e8f0!important;background:#1e2535!important;
border-color:#2a3040!important}
.swagger-ui .btn.authorize{color:#27ae60!important;
border-color:#27ae60!important;background:transparent!important}
.swagger-ui .btn.execute{background:#7c3aed!important;
border-color:#7c3aed!important;color:#fff!important}
.swagger-ui section.models{background:#0f1117!important;border-color:#2a3040!important}
.swagger-ui section.models h4{color:#e2e8f0!important}
.swagger-ui section.models .model-container{background:#161b27!important;
border-color:#2a3040!important}
.swagger-ui .model-box{background:#1e2535!important;border-color:#2a3040!important}
.swagger-ui .model{color:#e2e8f0!important}
.swagger-ui .model-title{color:#a78bfa!important}
.swagger-ui .prop-type{color:#7dd3fc!important}
[class*="json-schema-2020-12"]{background:#1e2535!important;
color:#e2e8f0!important;border-color:#2a3040!important}
.json-schema-2020-12-head__type{color:#a78bfa!important}
.json-schema-2020-12-keyword,.json-schema-2020-12-keyword__name{color:#7dd3fc!important}
.json-schema-2020-12-expand-deep-button{color:#8892a4!important;
background:transparent!important;border:none!important}
.swagger-ui .responses-inner{background:#0f1117!important}
.swagger-ui .microlight{background:#161b27!important;color:#e2e8f0!important}
.swagger-ui a{color:#a78bfa!important}
.swagger-ui span,.swagger-ui label{color:#e2e8f0!important}
.swagger-ui .markdown p,.swagger-ui .renderedMarkdown p{color:#e2e8f0!important}
hr{border-color:#2a3040!important}
</style>"""
