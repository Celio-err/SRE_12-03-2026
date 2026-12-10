import base64
from datetime import date
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from app.models import Estudante, FormEstudante


def hitung_idade(birth_date):
    if not birth_date:
        return None
    today = date.today()
    return today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))


def simpan_foto_base64(estudante, image_data):
    if image_data and ";base64," in image_data:
        header, imgstr = image_data.split(";base64,", 1)
        ext = header.split("/")[-1].split(";")[0] or "jpg"
        file_name = f"foto_{estudante.naran}_{date.today()}.{ext}"
        estudante.foto = ContentFile(base64.b64decode(imgstr), name=file_name)


def login_process(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect('dashboard')
        else:
            messages.error(request, 'Username ka password sala. Favor prenxe ho loos!')
    return render(request, 'index.html')


def logout_process(request):
    logout(request)
    return redirect('index')


@never_cache
@login_required(login_url='index')
def RejistuEstudante(request):
    if request.method == 'POST':
        form = FormEstudante(request.POST, request.FILES)
        image_data = request.POST.get('image_data')

        if form.is_valid():
            estudante = form.save(commit=False)

            if image_data and ";base64," in image_data:
                try:
                    simpan_foto_base64(estudante, image_data)
                except Exception as e:
                    print(f"Error proses foto: {e}")

            estudante.idade = hitung_idade(estudante.data_moris)
            estudante.save()
            messages.success(request, "Dadus estudante rejistadu ho susesu.")
            return redirect('dashboard')
    else:
        form = FormEstudante()

    return render(request, 'rejistu_estudante.html', {
        'form': form,
        'edit_mode': False,
    })


@never_cache
@login_required(login_url='index')
def edit_estudante(request, pk):
    estudante_obj = get_object_or_404(Estudante, pk=pk)

    if request.method == 'POST':
        form = FormEstudante(request.POST, request.FILES, instance=estudante_obj)
        image_data = request.POST.get('image_data')

        if form.is_valid():
            est = form.save(commit=False)

            if image_data and ";base64," in image_data:
                try:
                    simpan_foto_base64(est, image_data)
                except Exception as e:
                    print(f"Erru iha prosesa foto: {e}")

            est.idade = hitung_idade(est.data_moris)
            est.save()
            messages.success(request, "Dadus estudante atualizadu ho susesu.")
            return redirect('dashboard')
    else:
        form = FormEstudante(instance=estudante_obj)

    return render(request, 'rejistu_estudante.html', {
        'form': form,
        'edit_mode': True,
    })


@never_cache
@login_required(login_url='index')
def delete_estudante(request, pk):
    estudante = get_object_or_404(Estudante, pk=pk)
    estudante.delete()
    messages.success(request, "Dadus estudante hamoos ona.")
    return redirect('dashboard')


def label_map(field_name):
    """code -> display name, read from the model field's choices.
    Returns {} when the field has no choices, so raw values are used instead."""
    return dict(Estudante._meta.get_field(field_name).flatchoices)


@never_cache
@login_required(login_url='index')
def dashboard(request):
    dept_labels = label_map('departamentu')
    mun_labels = label_map('munisipiu')

    estudante = Estudante.objects.all().order_by('-id')

    search_query = (request.GET.get('search') or '').strip()
    if search_query:
        q = search_query.lower()
        dept_codes = [c for c, label in dept_labels.items() if q in str(label).lower()]
        estudante = estudante.filter(
            Q(naran__icontains=search_query)
            | Q(departamentu__icontains=search_query)
            | Q(departamentu__in=dept_codes)
        )

    page_obj = Paginator(estudante, 10).get_page(request.GET.get('page'))

    totals = Estudante.objects.aggregate(
        total=Count('id'),
        mane=Count('id', filter=Q(sexu='M')),
        feto=Count('id', filter=Q(sexu='F')),
    )

    rows = (
        Estudante.objects
        .values('departamentu')
        .annotate(
            mane=Count('id', filter=Q(sexu='M')),
            feto=Count('id', filter=Q(sexu='F')),
        )
    )

    merged = {}
    for r in rows:
        code = r['departamentu']
        name = str(dept_labels.get(code, code) or '').strip() or 'N/A'
        d = merged.setdefault(name, {'departamentu': name, 'mane': 0, 'feto': 0})
        d['mane'] += r['mane']
        d['feto'] += r['feto']

    departamentu_stats = sorted(
        merged.values(), key=lambda d: d['mane'] + d['feto'], reverse=True
    )

    mun_rows = (
        Estudante.objects
        .values('munisipiu')
        .annotate(total=Count('id'))
    )

    merged_mun = {}
    for r in mun_rows:
        code = r['munisipiu']
        name = str(mun_labels.get(code, code) or '').strip() or 'N/A'
        merged_mun[name] = merged_mun.get(name, 0) + r['total']

    munisipiu_stats = [
        {'munisipiu': n, 'total': t}
        for n, t in sorted(merged_mun.items(), key=lambda x: x[1], reverse=True)
    ]

    context = {
        'total_estudante': totals['total'],
        'total_mane': totals['mane'],
        'total_feto': totals['feto'],
        'departamentu_stats': departamentu_stats,
        'munisipiu_stats': munisipiu_stats,
        'estudante': page_obj,
    }
    return render(request, 'dashboard.html', context)


@never_cache
@login_required(login_url='index')
def print_todos_kartaun(request):
    dept_labels = label_map('departamentu')
    queryset = Estudante.objects.all().order_by('-id')

    search_query = (request.GET.get('search') or '').strip()
    if search_query:
        q = search_query.lower()
        dept_codes = [c for c, label in dept_labels.items() if q in str(label).lower()]
        queryset = queryset.filter(
            Q(naran__icontains=search_query)
            | Q(departamentu__icontains=search_query)
            | Q(departamentu__in=dept_codes)
        )

    return render(request, 'print_kartaun.html', {
        'estudantes': queryset,
    })


@never_cache
@login_required(login_url='index')
def kartaun_estudante(request, pk):
    estudante = get_object_or_404(Estudante, pk=pk)
    return render(request, 'kartaun.html', {'estudante': estudante})