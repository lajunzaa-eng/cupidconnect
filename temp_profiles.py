from flask import render_template, request 
from flask_login import login_required, current_user 
 
@app.route('/profiles') 
@login_required 
def profiles_temp(): 
    # Dados de exemplo 
    users_list = [ 
        {'id': 1, 'name': 'Ana Silva', 'age': 28, 'city': 'SÆo Paulo', 'occupation': 'Designer', 'bio': 'Amo arte'}, 
        {'id': 2, 'name': 'Carlos Oliveira', 'age': 32, 'city': 'Rio', 'occupation': 'Engenheiro', 'bio': 'Gosto esportes'}, 
        {'id': 3, 'name': 'Mariana Santos', 'age': 25, 'city': 'BH', 'occupation': 'M‚dica', 'bio': 'Amo animais'}, 
    ] 
 
    class MockUser: 
        def __init__(self, data): 
            for key, value in data.items(): 
                setattr(self, key, value) 
 
    class MockPagination: 
        items = [MockUser(u) for u in users_list] 
        page = 1 
        per_page = 12 
        total = 3 
        pages = 1 
        has_next = False 
        has_prev = False 
        def iter_pages(self): 
            return [1] 
 
    return render_template('profiles.html', users=MockPagination()) 
