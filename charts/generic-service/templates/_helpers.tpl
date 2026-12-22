{{- define "generic-service.name" -}}
{{- .Values.nameOverride | default .Chart.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "generic-service.fullname" -}}
{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- $name := include "generic-service.name" . -}}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}

{{- define "generic-service.labels" -}}
app.kubernetes.io/name: {{ include "generic-service.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}

{{- define "generic-service.selectorLabels" -}}
app.kubernetes.io/name: {{ include "generic-service.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{/*
Spec du pod, partagée par le Deployment (service HTTP) et le CronJob (tâche
planifiée). Appel : include "generic-service.podSpec" (dict "root" $ "job" <bool>).
job=true : ni port ni sondes (un job s'exécute puis s'arrête), commande/args
optionnels (cronjob.command / cronjob.args), restartPolicy posé par l'appelant.
*/}}
{{- define "generic-service.podSpec" -}}
{{- $root := .root -}}
{{- $v := $root.Values -}}
# Non négociable — aucun toggle. cf. charte k8s atlas.
automountServiceAccountToken: false
securityContext:
  runAsNonRoot: true
  runAsUser: {{ $v.securityContext.runAsUser }}
  runAsGroup: {{ $v.securityContext.runAsGroup }}
  fsGroup: {{ $v.securityContext.fsGroup }}
containers:
  - name: {{ include "generic-service.name" $root }}
    image: "{{ $v.image.repository }}:{{ $v.image.tag }}"
    imagePullPolicy: {{ $v.image.pullPolicy }}
    {{- if and .job $v.cronjob.command }}
    command:
      {{- toYaml $v.cronjob.command | nindent 6 }}
    {{- end }}
    {{- if and .job $v.cronjob.args }}
    args:
      {{- toYaml $v.cronjob.args | nindent 6 }}
    {{- end }}
    securityContext:
      allowPrivilegeEscalation: false
      capabilities:
        drop: ["ALL"]
      runAsNonRoot: true
      runAsUser: {{ $v.securityContext.runAsUser }}
      readOnlyRootFilesystem: {{ $v.securityContext.readOnlyRootFilesystem }}
    {{- if not .job }}
    ports:
      - name: http
        containerPort: {{ $v.container.port }}
        protocol: TCP
    {{- end }}
    env:
      - name: {{ $v.container.portEnvName }}
        value: {{ $v.container.port | quote }}
      {{- range $v.env }}
      - name: {{ .name }}
        value: {{ .value | quote }}
      {{- end }}
    {{- if or $v.envFrom.configMapRef $v.envFrom.secretRef }}
    envFrom:
      {{- with $v.envFrom.configMapRef }}
      - configMapRef:
          name: {{ . }}
      {{- end }}
      {{- with $v.envFrom.secretRef }}
      - secretRef:
          name: {{ . }}
      {{- end }}
    {{- end }}
    {{- if not .job }}
    readinessProbe:
      httpGet:
        path: {{ $v.probes.path }}
        port: http
      initialDelaySeconds: {{ $v.probes.initialDelaySeconds }}
      periodSeconds: {{ $v.probes.periodSeconds }}
      timeoutSeconds: {{ $v.probes.timeoutSeconds }}
      failureThreshold: {{ $v.probes.failureThreshold }}
    livenessProbe:
      httpGet:
        path: {{ $v.probes.path }}
        port: http
      initialDelaySeconds: {{ $v.probes.initialDelaySeconds }}
      periodSeconds: {{ $v.probes.periodSeconds }}
      timeoutSeconds: {{ $v.probes.timeoutSeconds }}
      failureThreshold: {{ $v.probes.failureThreshold }}
    {{- end }}
    resources:
      requests:
        cpu: {{ $v.resources.requests.cpu }}
        memory: {{ $v.resources.requests.memory }}
        {{- if $v.gpu.enabled }}
        nvidia.com/gpu: "1"
        {{- end }}
      limits:
        cpu: {{ $v.resources.limits.cpu }}
        memory: {{ $v.resources.limits.memory }}
        {{- if $v.gpu.enabled }}
        nvidia.com/gpu: "1"
        {{- end }}
    {{- if or $v.volumes.enabled (and $v.securityContext.readOnlyRootFilesystem $v.tmpVolume.enabled) }}
    volumeMounts:
      {{- if $v.volumes.enabled }}
      {{- range $v.volumes.items }}
      - name: {{ .name }}
        mountPath: {{ .mountPath }}
      {{- end }}
      {{- end }}
      {{- if and $v.securityContext.readOnlyRootFilesystem $v.tmpVolume.enabled }}
      - name: tmp
        mountPath: /tmp
      {{- end }}
    {{- end }}
{{- if or $v.volumes.enabled (and $v.securityContext.readOnlyRootFilesystem $v.tmpVolume.enabled) }}
volumes:
  {{- if $v.volumes.enabled }}
  {{- range $v.volumes.items }}
  - name: {{ .name }}
    {{- if eq (.type | default "pvc") "emptyDir" }}
    emptyDir: {{ if .sizeLimit }}{sizeLimit: {{ .sizeLimit }}}{{ else }}{}{{ end }}
    {{- else }}
    persistentVolumeClaim:
      claimName: {{ .pvc.existingClaim | default (printf "%s-%s" (include "generic-service.fullname" $root) .name) }}
    {{- end }}
  {{- end }}
  {{- end }}
  {{- if and $v.securityContext.readOnlyRootFilesystem $v.tmpVolume.enabled }}
  - name: tmp
    emptyDir: {{ if $v.tmpVolume.sizeLimit }}{sizeLimit: {{ $v.tmpVolume.sizeLimit }}}{{ else }}{}{{ end }}
  {{- end }}
{{- end }}
{{- if $v.gpu.enabled }}
tolerations:
  - key: {{ $v.gpu.tolerationKey }}
    operator: {{ $v.gpu.tolerationOperator }}
    effect: {{ $v.gpu.tolerationEffect }}
  {{- with $v.tolerations }}
  {{- toYaml . | nindent 2 }}
  {{- end }}
{{- else }}
{{- with $v.tolerations }}
tolerations:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end }}
{{- with $v.nodeSelector }}
nodeSelector:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with $v.affinity }}
affinity:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end -}}
