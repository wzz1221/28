import Vue from 'vue'
import Router from 'vue-router'
import DashboardLayout from '@/layouts/DashboardLayout'
import Point1Page from '@/pages/Point1Page'
import Point2Page from '@/pages/Point2Page'

Vue.use(Router)

export default new Router({
  routes: [
    {
      path: '/',
      component: DashboardLayout,
      children: [
        { path: '', redirect: 'point1' },
        { path: 'point1', name: 'point1', component: Point1Page },
        { path: 'point2', name: 'point2', component: Point2Page }
      ]
    }
  ]
})
