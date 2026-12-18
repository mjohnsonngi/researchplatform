from django.urls import path

from . import views

app_name = 'finder'
urlpatterns = [
    path('', views.find, name='find'),
    path('export/', views.export, name='export'),
    path('exports/', views.exports_list, name='exports'),
    path('exports/<int:pk>/recipe.json', views.recipe, name='recipe'),
]
