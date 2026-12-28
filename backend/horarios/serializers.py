"""Serializadores de materias, grupos, docentes, salones y horario."""

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from constancias.models import Empleado, PlanEstudios
from constancias.pdf import texto_de
from constancias.periodos import SEMESTRE, semestre_de
from pagos.models import Concepto

from . import planeaciones, reloj
from .equivalentes import plan_en_texto
from .horario import materias_que_da
from .models import (
    CLASES_AL_DIA,
    HORAS_MAXIMAS,
    PERIODO,
    Academia,
    Checador,
    Clase,
    DiasDeClase,
    Docencia,
    Encuesta,
    Grupo,
    Hora,
    HoraPlaneada,
    Justificacion,
    Materia,
    MateriaDeDocente,
    Planeacion,
    PlazoDePlaneacion,
    Reunion,
    Salon,
    Turno,
    rango,
)


def _plan():
    """Uno de los planes que siguen en curso."""
    return serializers.PrimaryKeyRelatedField(
        queryset=PlanEstudios.objects.filter(activo=True)
    )


DIAS_DE_UN_SEMESTRE = 215


class MateriaSerializer(serializers.ModelSerializer):
    """Una materia de un plan."""

    plan = _plan()
    semestre = serializers.IntegerField(min_value=1, max_value=20)
    horas = serializers.IntegerField(read_only=True)
    horas_teoria = serializers.IntegerField(min_value=0, max_value=HORAS_MAXIMAS)
    horas_practica = serializers.IntegerField(min_value=0, max_value=HORAS_MAXIMAS)

    class Meta:
        model = Materia
        fields = [
            "id", "plan", "clave", "nombre", "semestre", "horas_teoria",
            "horas_practica", "horas", "optativa", "seguidas", "laboratorios",
        ]  # fmt: skip
        extra_kwargs = {"seguidas": {"min_value": 1, "max_value": CLASES_AL_DIA}}
        validators = []  # la clave repetida se dice abajo, junto a su campo

    def validate_clave(self, clave) -> str:
        """En mayúsculas, como en el plan."""
        return " ".join(clave.split()).upper()

    def _de(self, attrs, campo):
        """Lo que se manda o, al cambiar algo, lo que ya tenía."""
        return attrs.get(campo, getattr(self.instance, campo, None))

    def validate(self, attrs):
        """De un semestre del plan, con horas y su clave una sola vez en él."""
        if self.instance:
            attrs.pop("plan", None)  # al corregir, no cambia de plan
        plan = self._de(attrs, "plan")
        if self._de(attrs, "semestre") > plan.duracion_semestres:
            msg = f"El plan {plan.clave} tiene {plan.duracion_semestres} semestres."
            raise serializers.ValidationError({"semestre": msg})
        if not self._de(attrs, "horas_teoria") + self._de(attrs, "horas_practica"):
            msg = "Pon cuántas horas a la semana son, de teoría o de práctica."
            raise serializers.ValidationError({"horas_teoria": msg})
        horas = self._de(attrs, "horas_teoria") + self._de(attrs, "horas_practica")
        if (seguidas := self._de(attrs, "seguidas")) and seguidas * 5 < horas:
            msg = (
                f"Con {seguidas} al día no caben sus {horas} horas de lunes a viernes."
            )
            raise serializers.ValidationError({"seguidas": msg})
        otra = Materia.objects.filter(
            plan=plan, clave=self._de(attrs, "clave")
        ).exclude(pk=self.instance.pk if self.instance else None)
        if otra := otra.first():
            msg = f"Esa clave ya la tiene «{otra.nombre}»."
            raise serializers.ValidationError({"clave": msg})
        if self.instance and self._de(attrs, "nombre") != self.instance.nombre:
            attrs["revisada"] = False  # puede tener otras equivalentes
        return attrs


class EquivalenteSerializer(MateriaSerializer):
    """Una materia junto a las de otros planes."""

    plan_texto = serializers.SerializerMethodField()

    class Meta(MateriaSerializer.Meta):
        # Sin las dos últimas, que son para armar: serían una consulta por materia.
        fields = [*MateriaSerializer.Meta.fields[:-2], "plan_texto"]

    def get_plan_texto(self, materia) -> str:
        """«IMTC, plan A34»."""
        return plan_en_texto(materia.plan)


class RevisarSerializer(serializers.Serializer):
    """Las que son la misma, y las otras que se vieron y no lo son."""

    materias = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Materia.objects.all()
    )
    otras = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Materia.objects.all(), default=list
    )

    def validate_materias(self, materias):
        """Ninguna, o dos o más."""
        if len(set(materias)) == 1:
            msg = "Elige al menos dos materias."
            raise serializers.ValidationError(msg)
        return materias


class CargaSerializer(serializers.Serializer):
    """El Excel con las materias de un plan."""

    plan = _plan()
    archivo = serializers.FileField()


class GrupoSerializer(serializers.ModelSerializer):
    """Un grupo, cuántas de sus materias tienen docente y cuántas horas ya puestas."""

    texto = serializers.CharField(source="__str__")
    materias = serializers.IntegerField()
    con_docente = serializers.IntegerField()
    horas = serializers.IntegerField()
    puestas = serializers.IntegerField()
    # Intrasemestral o intersemestral; vacío, uno del semestre.
    tipo = serializers.CharField(source="encuesta.tipo", default="")

    class Meta:
        model = Grupo
        fields = [
            "id", "periodo", "plan", "semestre", "nombre", "texto", "materias",
            "con_docente", "horas", "puestas", "alumnos", "turno", "tipo",
        ]  # fmt: skip
        read_only_fields = fields


class CambiarGrupoSerializer(serializers.ModelSerializer):
    """Lo que hace falta para armar su horario."""

    class Meta:
        model = Grupo
        fields = ["alumnos", "turno"]
        extra_kwargs = {"alumnos": {"min_value": 1, "max_value": 1000}}


class _PorSemestreSerializer(serializers.Serializer):
    """Los grupos que se abren de un semestre y las optativas que llevan."""

    semestre = serializers.IntegerField(min_value=1, max_value=20)
    nombres = serializers.ListField(
        child=serializers.CharField(max_length=20), allow_empty=False, max_length=20
    )
    optativas = serializers.ListField(child=serializers.IntegerField(), default=list)
    # Entre todos los grupos del semestre: se reparten parejos.
    alumnos = serializers.IntegerField(
        min_value=1, max_value=5000, allow_null=True, default=None
    )

    def validate_nombres(self, nombres) -> list[str]:
        """En mayúsculas: así no hay un grupo «a» y otro «A»."""
        return [" ".join(n.split()).upper() for n in nombres]


class AbrirSerializer(serializers.Serializer):
    """Los grupos de una carrera; cada uno nace con las materias de su semestre."""

    periodo = serializers.RegexField(SEMESTRE)
    plan = _plan()
    semestres = _PorSemestreSerializer(many=True, allow_empty=False)

    def validate(self, attrs):
        """Cada grupo una sola vez y con materias; las optativas, de su semestre."""
        plan, periodo = attrs["plan"], attrs["periodo"]
        abiertos = set(
            Grupo.objects.filter(plan=plan, periodo=periodo).values_list(
                "semestre", "nombre"
            )
        )
        errores = []
        for s in attrs["semestres"]:
            de = f"{s['semestre']}.º semestre"
            suyas = Materia.objects.filter(plan=plan, semestre=s["semestre"])
            lleva = [m for m in suyas if not m.optativa or m.pk in s["optativas"]]
            if set(s["optativas"]) - {m.pk for m in lleva if m.optativa}:
                errores.append(f"{de}: una de las optativas no es de ese semestre.")
            elif not lleva:
                errores.append(
                    f"{de}: no tiene materias; elige alguna optativa o cárgalas."
                )
            for nombre in s["nombres"]:
                if (s["semestre"], nombre) in abiertos:
                    errores.append(f"{de}: el grupo {nombre} ya está abierto.")
                abiertos.add((s["semestre"], nombre))
            s["materias"] = lleva
        if errores:
            raise serializers.ValidationError({"semestres": errores})
        return attrs

    @transaction.atomic
    def create(self, datos) -> list[Grupo]:
        """Los abre todos o ninguno."""
        grupos = []
        for s in datos["semestres"]:
            for i, nombre in enumerate(s["nombres"]):
                # 65 en dos grupos son 33 y 32.
                suyos = s["alumnos"] and -(-(s["alumnos"] - i) // len(s["nombres"]))
                grupo = Grupo.objects.create(
                    periodo=datos["periodo"],
                    plan=datos["plan"],
                    semestre=s["semestre"],
                    nombre=nombre,
                    alumnos=suyos or None,
                )
                Clase.objects.bulk_create(
                    Clase(grupo=grupo, materia=m) for m in s["materias"]
                )
                grupos.append(grupo)
        return grupos


class AsignarSerializer(serializers.Serializer):
    """Quién da la materia; vacío, nadie todavía."""

    materia = serializers.IntegerField()
    docente = serializers.PrimaryKeyRelatedField(
        queryset=Empleado.objects.all(), allow_null=True
    )


class LlevarSerializer(serializers.Serializer):
    """Si el grupo lleva o no una materia."""

    materia = serializers.PrimaryKeyRelatedField(queryset=Materia.objects.all())
    lleva = serializers.BooleanField()


class SalonSerializer(serializers.ModelSerializer):
    """Un salón, con su nombre una sola vez."""

    class Meta:
        model = Salon
        fields = ["id", "nombre", "tipo", "lugares", "activo"]
        extra_kwargs = {"lugares": {"min_value": 1, "max_value": 1000}}

    def validate_nombre(self, nombre) -> str:
        """Sin espacios de más; «aula 1» y «Aula 1» son el mismo."""
        nombre = " ".join(nombre.split())
        otros = Salon.objects.exclude(pk=self.instance.pk if self.instance else None)
        if otros.filter(nombre__iexact=nombre).exists():
            msg = "Ya hay un salón con ese nombre."
            raise serializers.ValidationError(msg)
        return nombre


class DondeSerializer(serializers.Serializer):
    """Una materia del grupo y el salón en que se quiere poner; vacío, sin salón."""

    materia = serializers.IntegerField()
    salon = serializers.PrimaryKeyRelatedField(
        queryset=Salon.objects.filter(activo=True), allow_null=True, default=None
    )


class HoraSerializer(DondeSerializer):
    """Una hora de la semana, que se pone o se quita."""

    dia = serializers.ChoiceField(choices=Hora.Dia.choices)
    numero = serializers.IntegerField(min_value=1, max_value=CLASES_AL_DIA)
    va = serializers.BooleanField()


class TurnoSerializer(serializers.ModelSerializer):
    """De qué clase a qué clase del día; dos turnos pueden empalmarse."""

    horas = serializers.SerializerMethodField()

    class Meta:
        model = Turno
        fields = ["id", "nombre", "desde", "hasta", "horas"]
        extra_kwargs = {
            c: {"min_value": 1, "max_value": CLASES_AL_DIA} for c in ("desde", "hasta")
        }

    def get_horas(self, turno) -> str:
        """«7:00 a 12:50»."""
        return rango(turno.desde, turno.hasta)

    def validate_nombre(self, nombre) -> str:
        """Uno solo con ese nombre."""
        nombre = " ".join(nombre.split())
        otros = Turno.objects.exclude(pk=self.instance.pk if self.instance else None)
        if otros.filter(nombre__iexact=nombre).exists():
            msg = "Ya hay un turno con ese nombre."
            raise serializers.ValidationError(msg)
        return nombre

    def validate(self, attrs):
        """Que termine después de empezar."""
        desde = attrs.get("desde", getattr(self.instance, "desde", None))
        if attrs.get("hasta", getattr(self.instance, "hasta", None)) < desde:
            msg = "Tiene que terminar después de empezar."
            raise serializers.ValidationError({"hasta": msg})
        return attrs


def _horas_de_la_semana():
    """Horas escritas como ``dia * 100 + numero``."""
    validas = [
        d * 100 + n for d in Hora.Dia.values for n in range(1, CLASES_AL_DIA + 1)
    ]
    return serializers.ListField(
        child=serializers.ChoiceField(choices=validas),
        max_length=len(validas),
        required=False,
    )


class _MateriaQueDaSerializer(serializers.Serializer):
    """Una de las que da, y cómo la quiere."""

    materia = serializers.PrimaryKeyRelatedField(queryset=Materia.objects.all())
    de_a = serializers.IntegerField(
        min_value=1, max_value=6, allow_null=True, default=None
    )


class DocenciaSerializer(serializers.Serializer):
    """Lo que se anota de un docente para armar el horario."""

    horas_maximas = serializers.IntegerField(
        min_value=1, max_value=60, allow_null=True, required=False
    )
    no_puede = _horas_de_la_semana()
    prefiere = _horas_de_la_semana()
    materias = _MateriaQueDaSerializer(many=True, required=False)

    def validate_materias(self, materias):
        """Cada una una sola vez."""
        return list({m["materia"].pk: m for m in materias}.values())

    @transaction.atomic
    def guardar(self, empleado: Empleado) -> None:
        """Cambia solo lo que se manda."""
        datos = self.validated_data
        docencia, _ = Docencia.objects.get_or_create(empleado=empleado)
        for campo in ("horas_maximas", "no_puede", "prefiere"):
            if campo in datos:
                valor = datos[campo]
                valor = sorted(set(valor)) if isinstance(valor, list) else valor
                setattr(docencia, campo, valor)
        docencia.save()
        if "materias" in datos:
            docencia.materias.all().delete()
            MateriaDeDocente.objects.bulk_create(
                MateriaDeDocente(docencia=docencia, **m) for m in datos["materias"]
            )


class PropiaDocenciaSerializer(DocenciaSerializer):
    """Lo que dice el propio docente: no qué materias da ni cuántas horas."""

    horas_maximas = None

    @transaction.atomic
    def guardar(self, empleado: Empleado) -> None:
        """Las materias siguen siendo las que ya tenía; solo cambia cómo las quiere."""
        materias = self.validated_data.pop("materias", [])
        suyas = set(materias_que_da(empleado))
        super().guardar(empleado)
        for m in materias:
            if m["materia"] in suyas:
                empleado.docencia.materias.update_or_create(
                    materia=m["materia"], defaults={"de_a": m["de_a"]}
                )


class PeriodoSerializer(serializers.Serializer):
    """De qué semestre se habla."""

    periodo = serializers.RegexField(SEMESTRE)


class ArmarSerializer(PeriodoSerializer):
    """El semestre, y si también hay clases en sábado."""

    sabado = serializers.BooleanField(default=False)


class PublicarSerializer(PeriodoSerializer):
    """El semestre, y si los docentes ya pueden verlo."""

    publicado = serializers.BooleanField()


class HojasSerializer(PeriodoSerializer):
    """De quién son las hojas; sin ``id``, de todos. También las de vacaciones."""

    periodo = serializers.RegexField(PERIODO)
    de = serializers.ChoiceField(choices=["grupo", "docente", "salon"])
    id = serializers.IntegerField(required=False)


class ProyeccionSerializer(PeriodoSerializer):
    """De qué plan se quiere saber."""

    plan = _plan()


class CualEncuestaSerializer(PeriodoSerializer):
    """De qué materias extraordinarias se habla."""

    tipo = serializers.ChoiceField(choices=Encuesta.Tipo.choices)


def que_cobran_a_alumnos():
    """Los conceptos con que se puede cobrar una materia: quedan en su cuenta."""
    return Concepto.objects.filter(activo=True, en_cuenta=True, cada_ciclo=False)


class AbrirEncuestaSerializer(CualEncuestaSerializer):
    """Hasta cuándo se contesta, hasta cuándo se apuntan y con qué se cobra."""

    hasta = serializers.DateField()
    apuntarse_hasta = serializers.DateField(allow_null=True, default=None)
    empiezan = serializers.DateField(allow_null=True, default=None)
    concepto = serializers.PrimaryKeyRelatedField(
        queryset=que_cobran_a_alumnos(), allow_null=True, default=None
    )

    def validate(self, attrs):
        """Una nueva no nace cerrada; la que ya está se cierra con un día pasado."""
        hoy = timezone.localdate()
        if attrs["periodo"] < semestre_de(hoy):
            raise serializers.ValidationError({"periodo": "Ese semestre ya terminó."})
        ya = Encuesta.objects.filter(periodo=attrs["periodo"], tipo=attrs["tipo"])
        if attrs["hasta"] < hoy and not ya.exists():
            raise serializers.ValidationError({"hasta": "Ese día ya pasó."})
        # Quien repite en la otra la misma materia la debe aparte.
        otra = Encuesta.objects.filter(periodo=attrs["periodo"]).exclude(pk__in=ya)
        if attrs["concepto"] and otra.filter(concepto=attrs["concepto"]).exists():
            msg = (
                "Ya se usa en la otra encuesta de este semestre: pon uno para cada una."
            )
            raise serializers.ValidationError({"concepto": msg})
        return attrs


class MateriaDeEncuestaSerializer(CualEncuestaSerializer):
    """Una de sus materias."""

    materia = serializers.PrimaryKeyRelatedField(queryset=Materia.objects.all())


class SeAbreSerializer(MateriaDeEncuestaSerializer):
    """Si ya es seguro que se abre."""

    se_abre = serializers.BooleanField()


class ContestarSerializer(serializers.Serializer):
    """Las que llevaría un alumno; sin ninguna, se arrepintió."""

    encuesta = serializers.IntegerField()
    materias = serializers.ListField(child=serializers.IntegerField(), max_length=300)


class ApuntarseSerializer(serializers.Serializer):
    """A cuál materia se apunta o, si no ``va``, de cuál se quita."""

    encuesta = serializers.IntegerField()
    materia = serializers.IntegerField()
    va = serializers.BooleanField()


class PlazoDePlaneacionSerializer(serializers.ModelSerializer):
    """Hasta cuándo se piden y cuántas semanas de clase tiene el semestre."""

    class Meta:
        model = PlazoDePlaneacion
        fields = ["periodo", "hasta", "semanas"]


class EmpezarPlaneacionSerializer(serializers.Serializer):
    """De qué materia y de qué semestre."""

    periodo = serializers.RegexField(PERIODO)
    materia = serializers.PrimaryKeyRelatedField(queryset=Materia.objects.all())


class CriterioSerializer(serializers.Serializer):
    """Cuánto cuenta algo en la calificación."""

    que = serializers.CharField(max_length=100)
    porciento = serializers.IntegerField(min_value=1, max_value=100)


class HoraPlaneadaSerializer(serializers.ModelSerializer):
    """Una hora de clase, con lo que PRODEP pide de cada una."""

    class Meta:
        model = HoraPlaneada
        fields = ["numero", *planeaciones.CAMPOS]

    def validate_numero(self, numero):
        """Las que hay son las de la semana por las semanas."""
        planeacion = self.context["planeacion"]
        semanas = planeaciones.semanas_de(planeacion.periodo)
        if not 1 <= numero <= planeacion.materia.horas * semanas:
            raise serializers.ValidationError("El semestre no tiene esa hora.")
        return numero


class PlaneacionSerializer(serializers.ModelSerializer):
    """La carta descriptiva se escribe; lo demás es lo que ya se sabe y cómo va."""

    evaluacion = CriterioSerializer(many=True, max_length=10, required=False)

    class Meta:
        model = Planeacion
        fields = ["id", "objetivo", "metodologia", "evaluacion", "recursos"]

    def validate_evaluacion(self, criterios):
        """Se puede guardar a medias, pero no pasarse."""
        if sum(c["porciento"] for c in criterios) > 100:  # noqa: PLR2004
            raise serializers.ValidationError("Entre todos pasan de 100 %.")
        return [dict(c) for c in criterios]

    def update(self, planeacion, datos):
        """``evaluacion`` es una lista en la misma tabla, no otra tabla."""
        for campo, valor in datos.items():
            setattr(planeacion, campo, valor)
        planeacion.save()
        return planeacion

    def to_representation(self, p):
        """Con los datos generales y sus horas."""
        semanas = planeaciones.semanas_de(p.periodo)
        total = p.materia.horas * semanas
        horas = [
            {"numero": h.numero, **{c: getattr(h, c) for c in planeaciones.CAMPOS}}
            for h in p.horas.all()
            if h.numero <= total
        ]
        hechas = sum(all(h.values()) for h in horas)
        carta = planeaciones.carta_completa(p)
        return {
            **super().to_representation(p),
            "nombre": p.materia.nombre,
            "docente": p.docente.nombre,
            "periodo": p.periodo,
            "periodo_texto": texto_de(p.periodo),
            "programas": planeaciones.programas(p),
            "a_la_semana": p.materia.horas,
            "total": total,
            "horas": horas,
            "carta": carta,
            "hechas": hechas,
            "completa": carta and hechas >= total,
        }


class AcademiaSerializer(serializers.ModelSerializer):
    """Su nombre, quiénes la forman y quién la coordina."""

    class Meta:
        model = Academia
        fields = ["id", "periodo", "nombre", "coordina", "miembros"]

    def validate_nombre(self, nombre) -> str:
        """Sin espacios de más."""
        return " ".join(nombre.split())

    def validate(self, attrs):
        """No cambia de semestre, y en cada uno es una sola con ese nombre."""
        if self.instance:
            attrs["periodo"] = self.instance.periodo
        otras = Academia.objects.exclude(pk=self.instance.pk if self.instance else None)
        nombre = attrs.get("nombre", "")
        if otras.filter(periodo=attrs["periodo"], nombre__iexact=nombre).exists():
            msg = "Ya hay una academia con ese nombre en este semestre."
            raise serializers.ValidationError({"nombre": msg})
        return attrs

    @transaction.atomic
    def save(self, **kwargs):
        """Quien la coordina también es parte de ella."""
        academia = super().save(**kwargs)
        if academia.coordina:
            academia.miembros.add(academia.coordina)
        return academia


class ReunionSerializer(serializers.ModelSerializer):
    """Cuándo, dónde y para qué."""

    class Meta:
        model = Reunion
        fields = ["fecha", "desde", "hasta", "lugar", "asunto"]

    def validate(self, attrs):
        """De hoy en adelante, y que termine después de empezar."""

        def queda(campo):
            return attrs.get(campo, getattr(self.instance, campo, None))

        if queda("fecha") < timezone.localdate():
            raise serializers.ValidationError({"fecha": "Ese día ya pasó."})
        academia = self.instance.academia if self.instance else self.context["academia"]
        if semestre_de(queda("fecha")) > academia.periodo:
            msg = "Ese día ya es de otro semestre: convoca a los miembros de entonces."
            raise serializers.ValidationError({"fecha": msg})
        if queda("hasta") <= queda("desde"):
            raise serializers.ValidationError(
                {"hasta": "Debe terminar después de empezar."}
            )
        return attrs


class TraerAcademiasSerializer(serializers.Serializer):
    """A qué semestre se traen."""

    periodo = serializers.RegexField(SEMESTRE)


class ContestarReunionSerializer(serializers.Serializer):
    """Si va o no."""

    va = serializers.BooleanField()


class PasarListaSerializer(serializers.Serializer):
    """Quiénes fueron y qué se acordó."""

    fueron = serializers.ListField(
        child=serializers.IntegerField(min_value=1), min_length=1, max_length=200
    )
    acuerdos = serializers.CharField(max_length=5000)


class ChecadorSerializer(serializers.ModelSerializer):
    """El aparato, con su serie, o una pantalla: su enlace solo se dice al hacerlo."""

    serie = serializers.RegexField(
        r"^[A-Za-z0-9]{6,20}$",
        default=None,
        allow_blank=True,
        error_messages={"invalid": "Son solo letras y números, como en su etiqueta."},
    )
    enlace = serializers.CharField(read_only=True, default="")
    conectado = serializers.SerializerMethodField()
    desconocidos = serializers.SerializerMethodField()

    class Meta:
        model = Checador
        fields = [
            *("id", "nombre", "serie", "visto", "enlace"),
            *("conectado", "desconocidos", "adelantado"),
        ]
        read_only_fields = ["visto", "adelantado"]

    def validate_serie(self, valor: str | None) -> str | None:
        """Como la manda el aparato, y sin repetir; vacía es una pantalla."""
        valor = (valor or "").upper()
        if valor and Checador.objects.filter(serie=valor).exists():
            msg = "Ese número de serie ya está agregado."
            raise serializers.ValidationError(msg)
        return valor or None

    def get_conectado(self, checador: Checador) -> bool:
        """Si respondió hace poco."""
        return reloj.conectado(checador)

    def get_desconocidos(self, checador: Checador) -> list[str]:
        """Los números que mandó y no son de nadie."""
        return reloj.sin_dueno(checador)


class ChecarSerializer(serializers.Serializer):
    """Lo que manda el celular."""

    codigo = serializers.CharField(max_length=200)


class DiasDeClaseSerializer(serializers.ModelSerializer):
    """El primer día de clases, el último y la tolerancia."""

    periodo = serializers.RegexField(PERIODO)  # si ya están, se cambian

    class Meta:
        model = DiasDeClase
        fields = ["periodo", "desde", "hasta", "tolerancia"]

    def validate(self, attrs):
        """Caben en un semestre."""
        if not 0 <= (attrs["hasta"] - attrs["desde"]).days <= DIAS_DE_UN_SEMESTRE:
            msg = "Debe ser después del primer día y del mismo semestre."
            raise serializers.ValidationError({"hasta": msg})
        return attrs


class RangoSerializer(serializers.Serializer):
    """De qué día a qué día."""

    desde = serializers.DateField()
    hasta = serializers.DateField()

    def validate(self, attrs):
        """Hasta un semestre a la vez."""
        if not 0 <= (attrs["hasta"] - attrs["desde"]).days <= DIAS_DE_UN_SEMESTRE:
            msg = "Elige hasta un semestre, con el primer día antes del último."
            raise serializers.ValidationError({"hasta": msg})
        return attrs


class JustificacionSerializer(serializers.ModelSerializer):
    """Qué días y por qué."""

    docente_nombre = serializers.CharField(source="docente.nombre", read_only=True)
    motivo_texto = serializers.CharField(source="get_motivo_display", read_only=True)

    class Meta:
        model = Justificacion
        fields = [
            "id",
            "docente",
            "docente_nombre",
            "desde",
            "hasta",
            "motivo",
            "motivo_texto",
            "nota",
            "estado",
            "respuesta",
        ]
        read_only_fields = ["docente", "estado", "respuesta"]

    def validate(self, attrs):
        """Los días en orden, y con «Otro motivo» se dice cuál."""
        if not 0 <= (attrs["hasta"] - attrs["desde"]).days <= DIAS_DE_UN_SEMESTRE:
            msg = "El último día va después del primero."
            raise serializers.ValidationError({"hasta": msg})
        if attrs["motivo"] == Justificacion.Motivo.OTRO and not attrs.get("nota"):
            raise serializers.ValidationError({"nota": "Di cuál es el motivo."})
        return attrs


class ResolverSerializer(serializers.Serializer):
    """Si se acepta; si no, por qué."""

    acepta = serializers.BooleanField()
    respuesta = serializers.CharField(max_length=300, allow_blank=True, default="")

    def validate(self, attrs):
        """A quien no se le acepta se le dice por qué."""
        if not attrs["acepta"] and not attrs["respuesta"]:
            raise serializers.ValidationError({"respuesta": "Di por qué no se acepta."})
        return attrs


class AnotarAsistenciaSerializer(serializers.Serializer):
    """Qué clase sí dio."""

    docente = serializers.PrimaryKeyRelatedField(queryset=Empleado.objects.all())
    fecha = serializers.DateField()
    inicio = serializers.TimeField()
